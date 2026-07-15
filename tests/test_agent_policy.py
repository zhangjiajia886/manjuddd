import pytest

from manju.domain.agent_policy import AgentPolicy, QualityGate


def test_create_agent_policy_with_versioning() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        allowed_actions={"generate_script", "generate_structure"},
        forbidden_actions={"delete_project"},
        tool_allowlist={"rag_search"},
        model_call_points={"script_generation"},
        max_iterations=3,
        quality_gate=QualityGate(min_quality_score=0.7, max_retries=2),
    )

    assert policy.policy_id == "plan_agent_policy"
    assert policy.policy_version == 1
    assert policy.enabled is True
    assert policy.max_iterations == 3


def test_allowed_and_forbidden_actions() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        allowed_actions={"generate_script"},
        forbidden_actions={"delete_project"},
    )

    assert policy.allows_action("generate_script") is True
    assert policy.allows_action("delete_project") is False
    assert policy.allows_action("unknown_action") is False


def test_ensure_action_allowed_raises_on_forbidden() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        forbidden_actions={"delete_project"},
    )

    with pytest.raises(ValueError, match="forbidden"):
        policy.ensure_action_allowed("delete_project")


def test_tool_and_model_call_point_allowlist() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        tool_allowlist={"rag_search"},
        model_call_points={"script_generation"},
    )

    assert policy.allows_tool("rag_search") is True
    assert policy.allows_tool("web_browse") is False
    assert policy.allows_model_call_point("script_generation") is True
    assert policy.allows_model_call_point("image_generation") is False


def test_empty_allowlist_permits_all_tools() -> None:
    policy = AgentPolicy.create(policy_id="p", policy_version=1)

    assert policy.allows_tool("anything") is True
    assert policy.allows_model_call_point("anything") is True


def test_quality_gate_passes() -> None:
    gate = QualityGate(min_quality_score=0.8, max_retries=3)

    assert gate.passes(0.9) is True
    assert gate.passes(0.5) is False
    assert gate.passes(None) is False


def test_enabled_version_switch() -> None:
    policy = AgentPolicy.create(policy_id="p", policy_version=1)
    policy.disable()
    assert policy.enabled is False
    policy.enable()
    assert policy.enabled is True


def test_max_iterations_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_iterations"):
        AgentPolicy.create(policy_id="p", policy_version=1, max_iterations=0)


def test_policy_snapshot_contains_full_config() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=2,
        allowed_actions={"generate_script"},
        forbidden_actions={"delete_project"},
    )

    snapshot = policy.snapshot()

    assert snapshot["policy_id"] == "plan_agent_policy"
    assert snapshot["policy_version"] == 2
    assert snapshot["allowed_actions"] == ["generate_script"]
    assert snapshot["forbidden_actions"] == ["delete_project"]
