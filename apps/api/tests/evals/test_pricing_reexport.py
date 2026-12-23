from app.core.llm_pricing import call_cost_micropence as app_call_cost_micropence
from evals.pricing import call_cost_micropence as eval_call_cost_micropence


def test_evals_pricing_reexports_app_pricing_function_identity() -> None:
    assert eval_call_cost_micropence is app_call_cost_micropence