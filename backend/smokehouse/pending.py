"""空桩统一回包。调用方看得出哪一刀、读到了什么、有没有落库。

主链路切口在只预览之上，还会给出 `status`（pending / blocked / started /
already-started 等）、`wrote`（是否真的落库）和 `path`（正确性口径单选）。
"""


def pack(
    cut: int,
    title: str,
    text: str,
    observation: dict,
    preview: dict | None = None,
    *,
    status: str = "pending",
    wrote: bool = False,
    path: str | None = None,
    clock_started: bool | None = None,
) -> dict:
    body = {
        "status": status,
        "cut": cut,
        "title": title,
        "wrote": wrote,
        "observation": {"text": text, **observation},
    }
    if path is not None:
        body["path"] = path
    if clock_started is not None:
        body["clock_started"] = clock_started
    if preview is not None:
        body["preview"] = preview
    return body
