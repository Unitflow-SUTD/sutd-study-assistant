"""Resolve study requests to a course and an explicit teaching-week scope."""
import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import zip_longest


TASKS = {
    "preview": "带学生做课前预习。围绕讲义中的概念和例子教学，指出必要的前置知识，并给出课件引用。",
    "homework": "带学生完成课后作业。从所选周原文辨认题面、要求与交付物并附引用。找不到题面时请学生贴出题目，不得把例题或自拟题当成布置的作业。",
    "review": "带学生按所选范围复习。说明原文覆盖了哪些周，按学生的作答调整讲解；不要臆测缺失的课件或学生的掌握程度。",
}
@dataclass(frozen=True)
class StudyStep:
    zh: str
    en: str
    task_zh: str
    task_en: str
    instruction: str
    class_example: bool = False


CURRICULUM = {
    "preview": {
        "quick": (
            StudyStep("目标与概念", "Goals and concepts",
                      "读目标页，用自己的话写一句话解释一个关键术语。",
                      "Read the learning objectives and define one key term in your own words.",
                      "请学生先读讲义目标页或首个主题页，沿用老师的术语讲清一个核心概念，让学生用自己的话解释它。"),
            StudyStep("例题与理解", "Worked examples",
                      "看讲义里的例题或演示，写下你预测的下一步和理由。",
                      "Read a worked example or demo. Predict the next step and write why.",
                      "回到老师的一道例题、图表或操作演示，引用相应页，让学生先预测关键一步，作答后再对照讲义解释。",
                      class_example=True),
            StudyStep("自测与回顾", "Self-check and recap",
                      "合上讲义，回答一道短题，记下一个想在课上问的问题。",
                      "Close your notes, answer a short question and jot down one question for class.",
                      "围绕本周目标给一道闭卷自测，等学生回答，对照原页指出一处应带到课堂的问题。"),
        ),
        "deep": (
            StudyStep("导读与目标", "Read the learning goals",
                      "从老师的学习目标中选一项，写出理解它需要的前置知识。",
                      "Choose one learning objective and name a prerequisite you would need.",
                      "按老师的讲义顺序，从有原文的目标或章节标题选两项学习目标，指给学生起读页，请学生找出一项前置知识。"),
            StudyStep("拆解关键概念", "Unpack the concepts",
                      "对照讲义里的两处定义，用自己的话说清两个概念哪里不同。",
                      "Compare two definitions in the notes and explain how the concepts differ.",
                      "沿老师的定义、符号或流程逐层解释两个相关概念，引用定义所在页。请学生说明它们的区别或适用条件。"),
            StudyStep("跟做讲义例题", "Work through a class example",
                      "跟做讲义例题的一段，预测改变一个条件后结果会怎样。",
                      "Work through part of a class example and predict what changes if one condition differs.",
                      "找讲义中最能说明刚才概念的例题、公式或图表，让学生按老师的步骤重做一段。等学生尝试后，追问改变一个条件会发生什么。",
                      class_example=True),
            StudyStep("自测与课堂问题", "Self-check and questions for class",
                      "闭卷把概念用在一个新情境中，写下仍需在课堂确认的问题。",
                      "Apply the concept to a new situation without notes and write one question for class.",
                      "让学生合上讲义，把刚才的概念用在一个小问题上。结合学生的答案回到对应页订正，整理一个值得上课问的问题。"),
        ),
    },
    "homework": {
        "quick": (
            StudyStep("读题与要求", "Read the task",
                      "读原题，用一句话写清这道题要交什么。",
                      "Read the assignment and state in one sentence what you need to submit.",
                      "引用本周真实题面，找出交付物和一项关键限制，让学生确认要做哪一题。找不到题面就请学生贴原题。"),
            StudyStep("逐步作答", "Work through it",
                      "自己做关键一步，写出推理、计算或代码的一个中间结果。",
                      "Try the key step yourself and show one intermediate result from your reasoning, calculation or code.",
                      "围绕已确认的一题，找老师讲过的对应方法，给一个起步提示，让学生自己完成关键计算、推理或实现。"),
            StudyStep("检查与订正", "Check and revise",
                      "对照题面的一条限制，指出你的解答在哪一步满足它。",
                      "Pick one constraint from the brief and check your answer against it.",
                      "请学生用题面的一条要求检查自己的解答，指出一个具体订正点。没有解答时先请学生贴出尝试。"),
        ),
        "deep": (
            StudyStep("核对题面", "Read the assignment brief",
                      "从原题中列出已知条件、所求结果和交付物。",
                      "List the givens, the result you need to find and what you must hand in.",
                      "逐条从真实题面找出已知条件、交付物和限制，引用题面；评分标准只取自老师明列的要求，请学生复述目标。"),
            StudyStep("对照讲义选方法", "Choose a method from class",
                      "从老师讲过的方法中选一种，写一句它适合这道题的理由。",
                      "Choose a method from the handout and explain why it fits this problem.",
                      "从本周讲义找与这道题相关的定义或例题，注明原页。让学生比较一个可行方法和它的适用条件，再选解题路线。"),
            StudyStep("分步尝试", "Build your solution",
                      "分步写出自己的解法，验证一个中间结果或边界情况。",
                      "Work through your solution and verify an intermediate result or an edge case.",
                      "让学生先给出解题草稿或中间结果，沿老师的方法针对卡住的一步给最小提示，接着请学生验证结果或边界情况。"),
            StudyStep("核验交付物", "Check the submission",
                      "逐项核对题面要求，补上一处遗漏或写出已满足要求的证据。",
                      "Check each requirement. Fix one omission or point out where your work meets it.",
                      "对照题面或评分表逐项核对学生已写的解答，分清已满足和未展示的证据，请学生先修正一个有影响的遗漏。"),
        ),
    },
    "review": {
        "quick": (
            StudyStep("知识梳理", "Map key concepts",
                      "回忆两个知识点，用一句话说明它们的联系。",
                      "Recall two ideas from the selected material and explain how they are connected.",
                      "在所选周次中挑出课件实际覆盖的两个重点，引用起读页，请学生回忆两者的联系。跨多周时说明本次取样范围。"),
            StudyStep("诊断练习", "Practice questions",
                      "闭卷做一道诊断题，写下得出结论的理由。",
                      "Answer one practice question without notes and show how you reached your conclusion.",
                      "用讲义中的例子让学生闭卷尝试一个关键问题。给出反馈时点回原页，区分记忆失误和应用错误。",
                      class_example=True),
            StudyStep("查漏补缺", "Revisit weak spots",
                      "带着刚才的疑问重读对应页，订正或补全一次答案。",
                      "Revisit the cited page and use it to correct or expand your answer.",
                      "针对刚才作答暴露的一个薄弱点，引导学生重读原页并做一个短检查；还没作答就先请学生说出疑问。"),
        ),
        "deep": (
            StudyStep("梳理知识脉络", "Map the selected material",
                      "用箭头把讲义里的两三个主题连起来，说明一组联系。",
                      "Connect two or three topics from the handouts and explain one link between them.",
                      "根据所选周次真实讲义列出两三个相互依赖的主题和起读页，说明本次实际覆盖哪些周，请学生先画出一组联系。"),
            StudyStep("闭卷回忆", "Recall without notes",
                      "闭卷比较一组容易混淆的概念，再用讲义核对一个条件。",
                      "Distinguish two similar concepts from memory, then check one condition in the notes.",
                      "从老师的定义、方法或相似术语选一组做闭卷辨析。等学生解释之后，对照原文补上一个缺失条件。"),
            StudyStep("迁移练习", "Apply and compare",
                      "把讲义方法用在一个条件不同的案例，比较前后两次判断。",
                      "Apply a handout method after changing one condition and compare your two conclusions.",
                      "选讲义中的代表例题，让学生把同一方法用于不同条件，说明保留或改变了什么。标明课件原题与自拟变化的边界。",
                      class_example=True),
            StudyStep("订正与复测", "Correct and retest",
                      "订正后换一道短题复测，记下下次还要重读的原页。",
                      "After a correction, try a new question and note a page to revisit next time.",
                      "根据本次真实作答定位一处薄弱点，引用复读页，再换一个小情境复测。收尾时给出下次复习的原文位置。"),
        ),
    },
}


def flow_catalog():
    return {kind: {depth: [{"zh": step.zh, "en": step.en,
                            "task": {"zh": step.task_zh, "en": step.task_en}} for step in steps]
                   for depth, steps in formats.items()} for kind, formats in CURRICULUM.items()}


_INTENTS = {"preview": "预习", "homework": "作业", "review": "复习"}
_NUMBER = r"[0-9０-９]{1,3}|[零〇一二两三四五六七八九十]{1,3}"
_RANGE = re.compile(rf"(?:第\s*)?({_NUMBER})\s*(?:周\s*)?(?:到|至|[-–—~～])\s*(?:第\s*)?({_NUMBER})\s*周")
_WEEK = re.compile(rf"(?:第\s*)?({_NUMBER})\s*周")
_ALL = re.compile(r"全部|所有(?:的)?周|全(?:部)?学期|整(?:个|门|学期)|全课程|总复习")
_REQUEST = re.compile(r"^(?:请|帮|带|让|我|咱|们|想|希望|要|需要|一起|开始|打算|准备|接下来|先|来|做|进行|计划|能|可以|一下|系统|重新|试试|否|给|现在|这门课|这周|本周|本门课|全部|全课|总|完成|今天|一次|把|对|的|课前|课后|阶段|期末|\s)*$")
_START_TAIL = re.compile(r"\s*(?:一下)?(?:本周|这周|这门课|所有周次|整门课)?(?:课程|课)?(?:的)?(?:全部)?(?:内容)?[吧。！!\s]*")
_START_VERB = re.compile(r"想|开始|带|帮|做|要|重新|打算|计划|一起|准备|来|希望|完成")
END = re.compile(r"^(?:请)?(?:结束|退出|停止)(?:这次|当前|本次)?(?:预习|作业(?:辅导)?|复习|学习流程)[吧。！!\s]*$|^(?:切换到|回到)普通问答[吧。！!\s]*$")
NEXT = re.compile(r"(?:请)?(?:继续下一步|进入下一步|下一步)[吧。！!\s]*")
_CHANGE_WEEKS = re.compile(rf"\s*(?:改为|改成|换到|换成|切换到)?\s*(?:{_RANGE.pattern}|{_WEEK.pattern}|全部周次|全部|整门课程)\s*[。！!]?\s*")
_HOMEWORK_FILE = re.compile(r"assignment|homework|problem[ _-]*set|\bhw\d*\b|作业|习题", re.I)

_EN_RANGE = re.compile(r"\bweeks?\s+(\d{1,3})\s*(?:to|through|[-–—])\s*(?:week\s+)?(\d{1,3})\b", re.I)
_EN_WEEK = re.compile(r"\bweek\s+(\d{1,3})\b", re.I)
_EN_ALL = re.compile(r"\b(?:all(?:\s+(?:weeks?|materials?))?|everything|(?:the\s+)?(?:whole|entire)\s+course)\b", re.I)
_EN_CHANGE = re.compile(r"\s*(?:(?:change|switch)\s+to\s+)?(?:weeks?\s+\d{1,3}(?:\s*(?:to|through|[-–—])\s*(?:week\s+)?\d{1,3})?|all(?:\s+weeks)?|(?:the\s+)?(?:whole|entire)\s+course)\s*[.!]?\s*", re.I)
_EN_NEXT = re.compile(r"(?:(?:go|move|continue)(?:\s+on)?\s+to\s+(?:the\s+)?)?next\s+step[.!]?", re.I)
_EN_END = re.compile(r"(?:(?:end|finish|exit|stop) (?:the |this )?(?:study (?:flow|session|plan)|workflow|preview|review|homework)|(?:go )?back to (?:normal|regular) (?:chat|questions))[.!]?", re.I)
_DEPTH = re.compile(
    r"(?P<deep>(?:用|花|约)?\s*(?:40|四十)\s*分钟(?:左右)?|(?:详细|深入|深度(?!学习)|复杂(?!度))(?:版|模式|地)?"
    r"|\b(?:in detail|(?:an? )?(?:in[- ]depth|detailed|deep(?!\s+learning\b)|thorough)(?: mode)?)\b"
    r"|\b(?:(?:for|in|use|I have)\s+)?(?:about\s+)?40[ -]*(?:minutes?|mins?)\b(?:\s+to\b)?)"
    r"|(?P<quick>(?:用|花|约)?\s*(?:20|二十)\s*分钟(?:左右)?|(?:简单|简明|简短|快速)(?:版|模式|地)?"
    r"|\b(?:briefly|(?:an? )?(?:quick|simple|brief|short)(?: mode)?)\b"
    r"|\b(?:(?:for|in|use|I have)\s+)?(?:about\s+)?20[ -]*(?:minutes?|mins?)\b(?:\s+to\b)?)", re.I)

# Only explicit study requests start a workflow; ordinary questions can mention homework or a review.
_EN_COMMAND = re.compile(
    r"^(?:(?:please|can you|could you|I want to|I'd like to|I would like to|let's|help me(?: to)?|guide me(?: through)?|give me|do(?: a)?|start)\s+)*"
    r"(?P<action>preview|prepare for|review|revise|(?:work (?:on|through)|do|complete|finish)\s+|with\s+|homework\b|assignments?\b)"
    r"(?P<scope>.*)$", re.I)


def english_intent(question):
    command = _EN_COMMAND.fullmatch(question.strip().replace("’", "'"))
    if not command:
        return None
    action = command["action"].strip().lower()
    scope = command["scope"].strip().lower()
    if action in ("preview", "prepare for", "review", "revise"):
        kind = "review" if action in ("review", "revise") else "preview"
    else:
        kind = "homework"
        if action not in ("homework", "assignment", "assignments") and not re.search(r"\b(?:homework|assignments?|problem set)\b", scope):
            return None
    # After the imperative, accept course/week scopes. Personal requests such as “review my answer”
    # and “help me with question 2 of my homework” stay in the running conversation.
    if not re.fullmatch(r"(?:(?:the|this|my|for|from|in|on|of|all|whole|entire|everything|week(?:s|'s)?|to|through|class|course|lecture|materials?|content|homework|assignments?|problem set|\d+)\b|[\s.!?'–—-])*", scope):
        return None
    return kind


def week_number(text):
    if text.isdecimal():
        return int(text)
    digits = dict(zip("零〇一二两三四五六七八九", (0, 0, 1, 2, 2, 3, 4, 5, 6, 7, 8, 9)))
    if "十" in text:
        tens, ones = text.split("十", 1)
        if (not tens or tens in digits) and (not ones or ones in digits):
            return digits.get(tens, 1) * 10 + digits.get(ones, 0)
    return digits.get(text)


@dataclass
class Plan:
    kind: str
    weeks: list | None
    step: int = 0
    continuing: bool = False
    advancing: bool = False
    initial_request: str = ""
    depth: str = "quick"

    def step_instruction(self):
        step = CURRICULUM[self.kind][self.depth][self.step]
        return step.instruction + " 本步学生要完成的活动：" + step.task_zh

    def step_title(self, language):
        step = CURRICULUM[self.kind][self.depth][self.step]
        return step.en if language == "en" else step.zh

    def uses_class_example(self):
        return CURRICULUM[self.kind][self.depth][self.step].class_example

    def saved(self):
        return {"kind": self.kind, "weeks": self.weeks, "depth": self.depth,
                **({"step": self.step} if self.weeks is not None else {})}

    def same_scope(self, saved):
        return bool(saved and saved["kind"] == self.kind and saved["weeks"] == self.weeks
                    and saved.get("depth", "quick") == self.depth)

    def label(self, language="zh-CN"):
        if self.weeks == []:
            return "All weeks" if language == "en" else "全部周次"
        start, end = self.weeks
        if language == "en":
            return f"Week {start}" if start == end else f"Weeks {start}–{end}"
        return f"第 {start} 周" if start == end else f"第 {start}–{end} 周"

    def includes(self, week):
        return self.weeks == [] or week is not None and self.weeks[0] <= week <= self.weeks[1]


def resolve_plan(question, mode, topic, language="zh-CN", depth=None):
    last = topic["messages"][-1].get("studyPlan") if topic["messages"] else None
    cue = _DEPTH.search(question)
    command = question
    if cue:
        command = " ".join(_DEPTH.sub(" ", question).split()).strip(" ,，.。!！()（）")
    kind = mode if mode in TASKS else None
    if mode == "ask":
        kind = english_intent(command)
        for name, word in _INTENTS.items():
            before, found, after = command.partition(word)
            if found and _REQUEST.fullmatch(_WEEK.sub("", _RANGE.sub("", before))):
                # A request to start studying, or a short command like “本周作业”, opens a flow.
                # A question referring to homework or revision belongs to the current conversation.
                if not _START_VERB.search(before) and not _START_TAIL.fullmatch(_WEEK.sub("", _RANGE.sub("", after))):
                    continue
                kind = name
                break
    if not kind and (not last or mode != "ask"):
        return None
    week = topic.get("week")
    weeks = [week, week] if week is not None else None
    changing_weeks = _CHANGE_WEEKS.fullmatch(command) or _EN_CHANGE.fullmatch(command)
    # A request to explain an idea in detail stays on the current lesson and its time budget.
    chosen_depth = last.get("depth", "quick") if last and not kind else "quick"
    if kind or changing_weeks or last["weeks"] is None:
        chosen_depth = depth or (cue.lastgroup if cue else chosen_depth)
    plan = Plan(kind or last["kind"], weeks if kind else last["weeks"], depth=chosen_depth)
    if not kind and last["weeks"] is not None and not changing_weeks:
        plan.step = last.get("step", 0)
        plan.continuing = True
        plan.advancing = bool(NEXT.fullmatch(question.strip()) or _EN_NEXT.fullmatch(question.strip()))
        if plan.advancing:
            if plan.step == len(CURRICULUM[plan.kind][plan.depth]) - 1:
                raise ValueError("This is the last step. Ask another question or finish this study flow."
                                 if language == "en" else "已经是最后一步。可以继续提问，或结束这次学习流程。")
            plan.step += 1
        return plan
    bounded = _RANGE.search(question) or _EN_RANGE.search(question)
    single = _WEEK.search(question) or _EN_WEEK.search(question)
    if not single and not kind and last["weeks"] is None:
        single = re.fullmatch(rf"\s*({_NUMBER})\s*[。！!]?\s*", command)
    if bounded:
        plan.weeks = [week_number(group) for group in bounded.groups()]
        if None in plan.weeks or plan.weeks[0] > plan.weeks[1]:
            raise ValueError("Choose weeks in ascending order, for example weeks 2–5."
                             if language == "en" else "请输入从小到大的起止周次，例如第 2 到第 5 周。")
    elif single:
        week = week_number(single.group(1))
        if week is not None:
            plan.weeks = [week, week]
    elif _ALL.search(question) or _EN_ALL.search(question):
        plan.weeks = []
    plan.continuing = not kind and plan.weeks is not None and plan.same_scope(last)
    if plan.continuing:
        plan.step = last.get("step", 0)
    if not kind and last["weeks"] is None and plan.weeks is not None:
        for message in reversed(topic["messages"]):
            if message.get("studyPlan") != last:
                break
            if message["role"] == "user":
                plan.initial_request = message["text"]
                if _INTENTS[plan.kind] in message["text"] or english_intent(message["text"]) == plan.kind:
                    break
    return plan


def ends_plan(question):
    return bool(END.fullmatch(question) or _EN_END.fullmatch(question.strip()))


_PREVIEW_LECTURE = re.compile(r"lecture|slides|讲义|课件|(?:^|[^a-z0-9])(?:w|wk|week)[ _-]*\d+", re.I)
_ANSWER_KEY = re.compile(r"(?:^|[^a-z0-9])(?:solutions?|answer[ _-]*key)(?![a-z0-9])|参考答案|习题解答", re.I)
_OBJECTIVES = re.compile(r"learning\s+(?:objectives|goals|outcomes)|lesson\s+objectives|学习目标|教学目标|本节目标", re.I)
_OUTLINE = re.compile(r"^\s*(?:syllabus|agenda|table of contents|course schedule|instructor\b|课程安排|教学大纲|教师简介|目录)", re.I)
_TASK = re.compile(r"\b(?:question|problem|task|exercise)\s*[:.#-]?\s*\d+\b|\bQ\s*\d+\s*[:.)]|第\s*[一二三四五六七八九十\d]+\s*题|题目[一二三四五六七八九十\d：:]", re.I)
_DELIVERY = re.compile(r"\bdeliverables?\b|\bsubmission (?:requirements|instructions)\b|\bwhat to submit\b|提交要求|交付物|评分标准", re.I)


def preview_file_rank(path):
    name = path.rsplit("/", 1)[-1]
    if _ANSWER_KEY.search(name):
        return 3
    if _HOMEWORK_FILE.search(path.replace("_", " ")):
        return 2
    return 0 if _PREVIEW_LECTURE.search(name) else 1


def opening_sections(source, kind):
    sections = [part for part in source["sections"] if part["text"].strip()]
    if len(sections) < 2:
        return sections[:1]
    if kind == "homework":
        task = next((s for s in sections if _TASK.search(s["text"][:1200]) and not _OUTLINE.match(s["text"])), None)
        requirements = next((s for s in sections if _DELIVERY.search(s["text"][:1200]) and s != task), None)
        if task:
            next_part = next((s for s in sections[sections.index(task) + 1:] if not _OUTLINE.match(s["text"])), None)
            return [s for s in (task, requirements or next_part) if s]
        if requirements:
            return [requirements]
    # Objectives often follow the cover and syllabus. Keep the original section IDs for citations.
    goal = next((i for i, part in enumerate(sections[:12]) if _OBJECTIVES.search(part["text"][:140])), None)
    start = goal if goal is not None else 0
    if goal is None and source["name"].lower().endswith((".pdf", ".ppt", ".pptx")) and len(sections[0]["text"].strip()) < 160:
        start = next((i for i, part in enumerate(sections[:12]) if len(part["text"].strip()) >= 160
                      and not _OUTLINE.match(part["text"])), 0)
    following = next((s for s in sections[start + 1:] if not _OUTLINE.match(s["text"])), None)
    return [sections[start], following] if following else [sections[start]]


def opening_files(files, kind):
    """Spread the opening examples across weeks before taking a second file from a week."""
    groups = defaultdict(list)
    for file in files:
        groups[file.get("week")].append(file)
    weeks = sorted(groups, key=lambda week: (week is None, week or 0))
    if len(weeks) > 6:
        sampled = [weeks[i * (len(weeks) - 1) // 5] for i in range(6)]
        weeks = sampled + [w for w in weeks if w not in sampled]
    for group in groups.values():
        if kind in ("preview", "review"):
            group.sort(key=lambda file: (preview_file_rank(file["sourcePath"]), file["sourcePath"]))
        else:
            group.sort(key=lambda file: (preview_file_rank(file["sourcePath"]) != 2,
                                         preview_file_rank(file["sourcePath"]), file["sourcePath"]))
    for row in zip_longest(*(groups[week] for week in weeks)):
        yield from (file for file in row if file)
