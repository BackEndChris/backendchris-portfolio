"""Static rules for the production files. Their behaviour is proven by scripts/rehearse_deploy.sh."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_TEXT = (ROOT / "compose.yml").read_text(encoding="utf-8")
COMPOSE = yaml.safe_load(COMPOSE_TEXT)
APP, DB = COMPOSE["services"]["portfolio-app"], COMPOSE["services"]["portfolio-db"]
DEPLOY = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")


def test_nothing_is_published_and_the_database_is_private():
    assert not any("ports" in service for service in COMPOSE["services"].values())
    assert APP["networks"] == ["web", "backend"] and DB["networks"] == ["backend"]
    assert COMPOSE["networks"]["web"]["external"] and COMPOSE["networks"]["backend"]["internal"]


def test_data_volume_cannot_be_removed_by_compose():
    assert COMPOSE["volumes"]["dbdata"]["external"]


@pytest.mark.parametrize("service", [APP, DB], ids=["app", "db"])
def test_every_service_is_limited_and_restarts(service):
    assert {"mem_limit", "cpus", "pids_limit"} <= set(service)
    assert service["restart"] == "unless-stopped"
    assert "no-new-privileges:true" in service["security_opt"]


def test_app_is_confined_and_does_not_get_the_superuser_password():
    assert APP["read_only"] and APP["cap_drop"] == ["ALL"]
    assert "POSTGRES_PASSWORD" not in str(APP) and "portfolio_app:" in APP["environment"]["DATABASE_URL"]
    assert "env_file" not in APP and "env_file" not in DB


def test_images_cannot_float():
    assert "IMAGE_TAG:?" in APP["image"] and "latest" not in APP["image"]
    assert "@sha256:" in DB["image"]
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    pulled = re.findall(r"^(?:ARG PYTHON_IMAGE=|COPY --from=(?=ghcr))(\S+)", dockerfile, re.MULTILINE)
    assert len(pulled) == 2 and all("@sha256:" in image for image in pulled)


def test_env_example_lists_every_required_variable_and_holds_no_real_value():
    example = (ROOT / "deploy" / "portfolio.env.example").read_text(encoding="utf-8")
    required = set(re.findall(r"\$\{(\w+):\?", COMPOSE_TEXT)) - {"IMAGE_TAG"}
    values = dict(line.split("=", 1) for line in example.splitlines() if re.match(r"^[A-Z_]+=", line))
    assert required <= set(values)
    assert all(v.startswith("CHANGE-ME") for k, v in values.items() if "PASSWORD" in k)


def test_proxy_trust_and_server_header_are_set_in_the_image():
    command = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert '"--forwarded-allow-ips", "172.30.0.2"' in command and '"--no-server-header"' in command


def test_deploy_script_never_downgrades_or_overwrites_content():
    assert "downgrade" not in DEPLOY and "seed replace" not in DEPLOY
    assert re.search(r'\[ "\$init" = true \].*\n.*app\.seed apply', DEPLOY), "seeding only on --init"
