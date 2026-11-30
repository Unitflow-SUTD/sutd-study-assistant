"""Resolve study actions against the saved conversation and its active source editions."""

ACTION_TASKS = {
    "passage": "围绕 anchor.quote 中学生选中的确切原文回答，并尽可能引用该选段。",
    "example": "为 anchor.answer 讲解的概念举一个具体的数字例子，列出数值与计算步骤。若它是一道自测题或提示，使用不同的数据，保留原题给学生解答。",
    "hint1": "针对 anchor.quizPrompt，仅提示应使用哪个概念或方法。不要代入数值、给出答案或解法。",
    "hint2": "针对 anchor.quizPrompt，结合已给的提示，只列出开头的一步算式或操作。停在第一步，保留最终答案。",
    "solution": "学生已主动请求完整解法。依据 anchor.quizPrompt 逐步解答并给出最终答案。",
    "feedback": "学生正在回答 anchor.quizPrompt。指出这次作答的正确点、具体错误及改进方向。只有明确选择完整解法时才给出解题全过程。",
}


def feedback_anchor(messages):
    if messages and messages[-1].get("quizPrompt"):
        return {"kind": "feedback", "messageIndex": len(messages) - 1}
    previous = messages[-1].get("anchor", {}) if messages else {}
    if previous.get("kind") in ("hint1", "hint2", "feedback"):
        return {"kind": "feedback", "messageIndex": previous["messageIndex"]}
    return None


def turns_in_scope(messages, active_paths):
    """Track scope across a turn and through its references to earlier turns."""
    visible = []
    for index, message in enumerate(messages):
        anchor = message.get("anchor", {})
        allowed = all(ref["path"] in active_paths for ref in message["citations"])
        if "page" in message:
            allowed = allowed and message["page"]["path"] in active_paths
        if anchor.get("kind") == "passage":
            allowed = allowed and anchor["path"] in active_paths
        elif "messageIndex" in anchor:
            target = anchor["messageIndex"]
            allowed = allowed and 0 <= target < index and visible[target]
        if message["role"] == "assistant" and index and messages[index - 1]["role"] == "user":
            allowed = allowed and visible[index - 1]
            visible[index - 1] = allowed
        visible.append(allowed)
    return visible


def resolve_action(topic, anchor, active_paths, visible):
    kind = anchor["kind"]
    if kind == "passage":
        section = next((part for source in topic["sources"] if source["path"] == anchor["path"]
                        for part in source["sections"] if part["id"] == anchor["id"]), None)
        if (anchor["path"] not in active_paths or section is None or not anchor["quote"].strip()
                or anchor["quote"] not in section["text"]):
            raise ValueError("选中的原文与当前对话的课件版本不符，请重新选择。")
        return anchor

    messages = topic["messages"]
    index = anchor["messageIndex"]
    if not 0 <= index < len(messages) or messages[index]["role"] != "assistant":
        raise ValueError("请选择这条对话中已有的学习助手回答。")
    target = messages[index]
    if not visible[index]:
        raise ValueError("这条回答引用的课件已不在当前资料范围内。")
    context = {**anchor, "citations": target["citations"]}
    if kind == "example":
        return {**context, "answer": target["text"],
                "originalQuestion": messages[index - 1]["text"] if index and messages[index - 1]["role"] == "user" else ""}
    if not target.get("quizPrompt"):
        raise ValueError("请选择有独立题干的自测题。")
    steps = {msg["anchor"]["kind"]: msg["text"] for i, msg in enumerate(messages[index + 1:], index + 1)
             if visible[i] and msg["role"] == "assistant" and msg.get("anchor", {}).get("messageIndex") == index}
    if kind in ("hint1", "hint2", "solution"):
        if kind in steps or "solution" in steps:
            raise ValueError("本题的这个步骤已完成，请查看已有回复。")
        if kind == "hint2" and "hint1" not in steps:
            raise ValueError("请先查看这道题的概念提示。")
    return {**context, "quizPrompt": target["quizPrompt"],
            "previousHints": [steps[key] for key in ("hint1", "hint2") if key in steps]}
