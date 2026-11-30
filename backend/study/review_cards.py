"""Course quiz bookmarks and local recall attempts."""
import json
import uuid

from pydantic import BaseModel, ConfigDict, Field


class ReviewCourse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course: str = Field(min_length=1, max_length=2048)


class SaveCard(ReviewCourse):
    topicId: str = Field(min_length=1, max_length=64)
    messageIndex: int = Field(ge=0)
    question: str | None = Field(default=None, max_length=20000)


class AnswerCard(ReviewCourse):
    id: str = Field(min_length=1, max_length=64)
    answer: str = Field(min_length=1, max_length=6000)


def card_view(row):
    return {"id": row["id"], "topicId": row["topic_id"], "messageIndex": row["message_index"],
            "question": row["question"], "practiced": row["last_answer"] is not None}


def review_material(messages, source_index, question):
    quiz = messages[source_index]
    result = {}
    if not quiz.get("quizPrompt") and quiz["text"] != question:
        result["originalQuiz"] = quiz["text"]
    for i in range(source_index + 1, len(messages)):
        message = messages[i]
        anchor = message.get("anchor") or {}
        if message["role"] != "assistant" or anchor.get("messageIndex") != source_index:
            continue
        if anchor["kind"] == "solution":
            result["solution"] = message["text"]
        elif anchor["kind"] == "feedback":
            result["feedback"] = message["text"]
            if messages[i - 1]["role"] == "user":
                result["originalAnswer"] = messages[i - 1]["text"]
    return result


def quiz_stem(workspace, root, data):
    with workspace.connection() as db:
        topic = db.execute("SELECT course,scope_mode,paths,messages FROM topics WHERE root=? AND id=?",
                           (root, data.topicId)).fetchone()
    if topic is None:
        raise ValueError("未找到这道题所在的对话。")
    course = topic["course"]
    if not course and topic["scope_mode"] == "selected":
        files = workspace.inventory(root).files
        keys = {files.get(path, {}).get("courseKey") for path in json.loads(topic["paths"])}
        if len(keys) == 1:
            course = keys.pop()
    if course != data.course:
        raise ValueError("这道题不属于所选课程。")
    messages = json.loads(topic["messages"])
    if data.messageIndex >= len(messages):
        raise ValueError("未找到要收藏的自测题。")
    quiz = messages[data.messageIndex]
    if quiz["role"] != "assistant" or quiz.get("mode") != "quiz" or (quiz.get("anchor") or {}).get("kind") not in (None, "passage"):
        raise ValueError("请选择原始自测题。")
    question = quiz.get("quizPrompt")
    if question:
        if data.question is not None and data.question.strip() != question:
            raise ValueError("题干与原题不一致，请重新打开对话。")
        return question
    excerpt = (data.question or "").strip()
    if not excerpt or excerpt not in quiz["text"]:
        raise ValueError("请从原回答中摘取一道完整题目。")
    return excerpt


def register_review_routes(router, workspace):
    with workspace.connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS review_cards (
            id TEXT PRIMARY KEY, root TEXT NOT NULL, course TEXT NOT NULL, topic_id TEXT NOT NULL,
            message_index INTEGER NOT NULL, question TEXT NOT NULL, last_answer TEXT,
            UNIQUE(root,course,topic_id,message_index,question)
        )""")

    @router.post("/review/list")
    def list_cards(data: ReviewCourse):
        with workspace.connection() as db:
            rows = db.execute("SELECT * FROM review_cards WHERE root=? AND course=? ORDER BY rowid",
                              (workspace.scope(), data.course))
            return {"cards": [card_view(row) for row in rows]}

    @router.post("/review/save")
    def save_card(data: SaveCard):
        root = workspace.scope()
        question = quiz_stem(workspace, root, data)
        key = (root, data.course, data.topicId, data.messageIndex, question)
        with workspace.connection(write=True) as db:
            db.execute("""INSERT INTO review_cards(id,root,course,topic_id,message_index,question)
                          VALUES (?,?,?,?,?,?) ON CONFLICT(root,course,topic_id,message_index,question) DO NOTHING""",
                       (uuid.uuid4().hex, *key))
            row = db.execute("""SELECT * FROM review_cards WHERE root=? AND course=? AND topic_id=?
                                AND message_index=? AND question=?""", key).fetchone()
            return card_view(row)

    @router.post("/review/answer")
    def answer_card(data: AnswerCard):
        answer = data.answer.strip()
        if not answer:
            raise ValueError("请先写下自己的答案。")
        with workspace.connection(write=True) as db:
            row = db.execute("""SELECT c.*,t.messages FROM review_cards c JOIN topics t
                                ON t.id=c.topic_id AND t.root=c.root WHERE c.id=? AND c.root=? AND c.course=?""",
                             (data.id, workspace.scope(), data.course)).fetchone()
            if row is None:
                raise ValueError("在这门课里没有找到这道复习题。")
            reference = review_material(json.loads(row["messages"]), row["message_index"], row["question"])
            db.execute("UPDATE review_cards SET last_answer=? WHERE id=?", (answer, row["id"]))
            return {"answer": answer, "previousAnswer": row["last_answer"], **reference}
