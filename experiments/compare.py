"""Rebuild M0/M1/M2 inputs using the frozen prompt policy. Optionally run vLLM on one case."""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "prompts.json").read_text())
SPECS = json.loads((HERE.parent / "server/data/reference.json").read_text())["specs"]


def prompt(category, condition):
    if condition not in ("M0", "M1", "M2"):
        raise ValueError(condition)
    if category == "alloy":
        k = CONFIG["komap"]
        return "\n".join(
            k[key] if key in k else k["KoMaP"][key] for key in k["order"][condition]
        )
    cfg = CONFIG["mvtec"]
    title, short = cfg["categories"][category]
    lines = [cfg["common"].format(product=title)]
    if condition != "M0":
        candidate = CONFIG["policy"][category]
        if candidate == "C":
            lines.append(short)
        else:
            mode = "baseline" if candidate == "A" else "sensitive"
            lines.extend([SPECS[category], CONFIG["domain"][mode]])
    if condition == "M2":
        lines.append(CONFIG["domain"]["reference"])
    return "\n".join(lines + [cfg["output"]])


def run(category, paths):
    from PIL import Image
    from transformers import AutoProcessor
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    cfg = json.loads((HERE / "model.json").read_text())
    options = cfg["engine"]
    params = cfg["komap" if category == "alloy" else "mvtec"]
    processor = AutoProcessor.from_pretrained(
        options["model"], revision=options["revision"]
    )
    engine = LLM(**options)
    decode = SamplingParams(
        **params["generation"],
        structured_outputs=StructuredOutputsParams(json=params["schema"]),
    )
    images = []
    for path in paths:
        with Image.open(path) as photo:
            height = 32 * round(photo.height * 28 / photo.width)
            images.append(
                photo.convert("RGB").resize((896, height), Image.Resampling.BICUBIC)
            )
    for condition in ("M0", "M1", "M2"):
        photos = images if condition == "M2" else images[:1]
        content = [{"type": "image", "image": im} for im in photos]
        content.append({"type": "text", "text": prompt(category, condition)})
        text = processor.apply_chat_template(
            [{"role": "user", "content": content}],
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = {"prompt": text, "multi_modal_data": {"image": photos}}
        answer = engine.generate([inputs], decode, use_tqdm=False)[0].outputs[0].text
        print(condition, answer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("category", choices=["alloy", *SPECS])
    parser.add_argument(
        "images", type=Path, nargs="*", help="Target, reference 1, reference 2"
    )
    args = parser.parse_args()
    if not args.images:
        for condition in ("M0", "M1", "M2"):
            print(condition, prompt(args.category, condition), sep="\n", end="\n\n")
    elif len(args.images) == 3:
        run(args.category, args.images)
    else:
        parser.error("Pass either no files or exactly three images")
