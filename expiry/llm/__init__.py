"""LLM provider interface, cache, and secret scrubber."""

from expiry.llm.base import (
    LLMCacheMissError,
    LLMConfigurationError,
    LLMMode,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    get_llm_mode,
)
from expiry.llm.cache import DiskLLMCache, compute_cache_key, get_cache_dir, request_cache_key
from expiry.llm.config import (
    DEFAULT_BENCH_JOBS,
    DEFAULT_BENCH_MAX_TOKENS,
    DEFAULT_BENCH_MODELS,
    DEFAULT_BENCH_REASONING_EFFORT,
    DEFAULT_BENCH_TEMPERATURE,
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_HELPER_MODEL,
    DEFAULT_HELPER_TEMPERATURE,
    get_bench_models_default,
    get_bench_reasoning_effort,
    get_helper_model,
    load_dotenv_once,
)
from expiry.llm.pricing import (
    DEFAULT_PRICES_PATH,
    ModelPrice,
    PriceTable,
    estimate_cost_usd,
    get_prices_path,
    load_price_table,
)
from expiry.llm.providers import (
    AnthropicProvider,
    MockLLMProvider,
    OpenAICompatibleProvider,
    build_provider,
)
from expiry.llm.scrubber import scrub_secrets
from expiry.llm.structured import (
    AnalyzerProposalPayload,
    extract_json_object,
    generate_structured,
)

__all__ = [
    "DEFAULT_BENCH_JOBS",
    "DEFAULT_BENCH_MAX_TOKENS",
    "DEFAULT_BENCH_MODELS",
    "DEFAULT_BENCH_REASONING_EFFORT",
    "DEFAULT_BENCH_TEMPERATURE",
    "DEFAULT_GEMINI_BASE_URL",
    "DEFAULT_HELPER_MODEL",
    "DEFAULT_HELPER_TEMPERATURE",
    "DEFAULT_PRICES_PATH",
    "AnthropicProvider",
    "AnalyzerProposalPayload",
    "DiskLLMCache",
    "LLMCacheMissError",
    "LLMConfigurationError",
    "LLMMode",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "MockLLMProvider",
    "ModelPrice",
    "OpenAICompatibleProvider",
    "PriceTable",
    "build_provider",
    "compute_cache_key",
    "estimate_cost_usd",
    "extract_json_object",
    "generate_structured",
    "get_bench_models_default",
    "get_bench_reasoning_effort",
    "get_cache_dir",
    "get_helper_model",
    "get_llm_mode",
    "get_prices_path",
    "load_dotenv_once",
    "load_price_table",
    "request_cache_key",
    "scrub_secrets",
]
