from app.core.llm_pricing import call_cost_pence as app_call_cost_pence
from evals.pricing import call_cost_pence as eval_call_cost_pence


def test_evals_pricing_reexports_app_pricing_function_identity() -> None:
    assert eval_call_cost_pence is app_call_cost_pence