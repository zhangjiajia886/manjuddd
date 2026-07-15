import pytest

from manju.domain.prompt_asset import PromptKind
from manju.domain.prompt_template import PromptTemplate


def test_create_prompt_template_with_explicit_variables() -> None:
    template = PromptTemplate.create(
        template_id="script_prompt",
        version=1,
        body="为项目 {{project_id}} 的剧集 {{episode_id}} 生成剧本。",
        variables=["project_id", "episode_id"],
        output_schema={"type": "object", "required": ["script"]},
    )

    assert template.template_id == "script_prompt"
    assert template.version == 1
    assert template.variables == ("project_id", "episode_id")


def test_variables_auto_extracted_from_body() -> None:
    template = PromptTemplate.create(
        template_id="script_prompt",
        version=1,
        body="生成 {{project_id}} 的内容，风格 {{style}}。",
    )

    assert template.variables == ("project_id", "style")


def test_undeclared_variable_in_body_raises() -> None:
    with pytest.raises(ValueError, match="undeclared"):
        PromptTemplate.create(
            template_id="t",
            version=1,
            body="使用 {{project_id}} 和 {{episode_id}}。",
            variables=["project_id"],
        )


def test_render_replaces_variables() -> None:
    template = PromptTemplate.create(
        template_id="t",
        version=1,
        body="项目 {{project_id}} 剧集 {{episode_id}}。",
    )

    rendered = template.render({"project_id": "p-1", "episode_id": "e-1"})

    assert rendered == "项目 p-1 剧集 e-1。"


def test_render_missing_value_raises() -> None:
    template = PromptTemplate.create(
        template_id="t",
        version=1,
        body="项目 {{project_id}}。",
    )

    with pytest.raises(ValueError, match="Missing values"):
        template.render({})


def test_prompt_template_snapshot() -> None:
    template = PromptTemplate.create(
        template_id="script_prompt",
        version=3,
        body="生成 {{project_id}}。",
        output_schema={"type": "object"},
    )

    snapshot = template.snapshot()

    assert snapshot["template_id"] == "script_prompt"
    assert snapshot["version"] == 3
    assert snapshot["variables"] == ["project_id"]
    assert snapshot["output_schema"] == {"type": "object"}


def test_new_fields_default_to_backward_compatible_values() -> None:
    template = PromptTemplate.create(
        template_id="t",
        version=1,
        body="生成 {{project_id}}。",
    )

    assert template.kind == PromptKind.STORYBOARD
    assert template.style_preset == ""
    assert template.positive_prefix == ""
    assert template.negative_preset == ""


def test_manju_fields_carried_into_snapshot() -> None:
    template = PromptTemplate.create(
        template_id="character_prompt",
        version=1,
        body="角色 {{name}}。",
        kind=PromptKind.CHARACTER,
        style_preset="3D精品",
        positive_prefix="(((masterpiece)))",
        negative_preset="lowres, bad anatomy",
    )

    snapshot = template.snapshot()

    assert snapshot["kind"] == str(PromptKind.CHARACTER)
    assert snapshot["style_preset"] == "3D精品"
    assert snapshot["positive_prefix"] == "(((masterpiece)))"
    assert snapshot["negative_preset"] == "lowres, bad anatomy"
