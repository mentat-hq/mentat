"""Vision testing for UI quality assurance."""

import base64
from typing import List, Dict, Any, Optional, Callable
from . import hardware, llm

def ask_marks(
    image_path: str,
    marks: List[Dict[str, Any]],
    question: str,
    model: Optional[str] = None,  # this machine's default
    chat: Optional[Callable[[dict], dict]] = None
) -> bool:
    """
    Query a local model about a numbered screenshot and a list of marks.
    Returns True if the response starts with "yes".
    """
    model = model or hardware.detect().model
    with open(image_path, "rb") as f:
        image_data = f.read()
        img_b64 = base64.b64encode(image_data).decode("utf-8")

    # Build a description of the marks
    marks_desc = "\n".join(
        [f"Number {m['number']}: {m['selector']} (Box: {m['box']})" for m in marks]
    )

    prompt = f"""
You are an expert UI quality assurance assistant.
You are looking at a screenshot of a web application.
The elements in this screenshot have been numbered for your convenience.
The following describes which numbers correspond to which CSS selectors:
{marks_desc}

Question: {question}
Answer only yes or no.
"""

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "images": [img_b64],
    }

    if chat:
        res = chat(payload)
    else:
        ask = [{"role": "user", "content": prompt, "images": [img_b64]}]
        res = {"response": llm.chat(llm.body(model, ask, hardware.detect().context), 120)["message"]["content"]}

    response = res.get("response", "").lower().strip()
    return response.startswith("yes")
