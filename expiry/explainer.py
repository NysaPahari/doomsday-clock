"""Plain-language one-sentence impact explanation for verified date/timezone failures."""

from __future__ import annotations

from expiry.llm import (
    DEFAULT_HELPER_TEMPERATURE,
    DiskLLMCache,
    LLMMode,
    LLMProvider,
    MockLLMProvider,
    build_provider,
    get_helper_model,
    get_llm_mode,
)
from expiry.safety import scrub_secrets


def _first_sentence(text: str) -> str:
    collapsed = " ".join(text.strip().split())
    if not collapsed:
        return ""
    for sep in (". ", "! ", "? "):
        if sep in collapsed:
            return collapsed.split(sep, 1)[0].rstrip(".!?") + "."
    return collapsed if collapsed.endswith((".", "!", "?")) else f"{collapsed}."


def explain_failure(
    entrypoint: str,
    *,
    oracle: str | None = None,
    frozen_time: str | None = None,
    error_message: str | None = None,
    provider: LLMProvider | None = None,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
) -> str:
    """Return a single-sentence plain-language impact summary for a verified failure."""
    clean_entry = scrub_secrets(entrypoint)
    clean_msg = scrub_secrets(error_message or "unexpected behavior")
    resolved_mode = get_llm_mode(mode)

    if resolved_mode == "mock":
        when = f"on {frozen_time}" if frozen_time else "under simulated date/timezone conditions"
        which = f" (Oracle {oracle})" if oracle else ""
        return (
            f"Function `{clean_entry}` fails {when}{which} due to {clean_msg}, "
            "which can cause incorrect calculations or service disruptions on that date."
        )

    if provider is not None:
        llm = provider
    elif resolved_mode == "mock":
        llm = MockLLMProvider(model="mock-explainer")
    else:
        llm = build_provider(get_helper_model())
    prompt = (
        f"In ONE plain-language sentence, explain the real-world user/business impact when "
        f"Python function `{clean_entry}` fails on {frozen_time or 'a future date'} "
        f"(Oracle {oracle or 'unknown'}): {clean_msg}"
    )
    resp = llm.generate(
        prompt,
        system_prompt="Respond with exactly one concise sentence in plain English.",
        temperature=DEFAULT_HELPER_TEMPERATURE,
        max_tokens=128,
        params={"kind": "impact_explanation", "entrypoint": clean_entry},
        mode=resolved_mode,
        cache=cache,
    )
    return _first_sentence(resp.content)
