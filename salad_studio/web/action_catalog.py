"""Pure-data action catalogue and ActionSpec metadata; no studio imports."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

EFFECT_CLASSES = ("selection", "local_store_write", "provider_op", "spend_destructive", "cloud_config")
CONFIRM_CLASSES = ("none", "confirm")


@dataclass(frozen=True)
class ActionSpec:
    name: str
    page: str = ""
    summary: str = ""
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    confirmation_class: str = "none"
    effect_class: str = "local_store_write"
    caller_scope: str = "any"
    is_async: bool = False
    result_projection: tuple[str, ...] = ()
    mutates_shared_state: bool = False

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["required"] = list(self.required)
        out["optional"] = list(self.optional)
        out["result_projection"] = list(self.result_projection)
        return out



DEFAULT_PAGE_ACTIONS: dict[str, tuple[str, ...]] = {
    "tokens": ("view", "save_key", "reveal", "check_keys"),
    "shell": ("view", "generate", "check_salad", "clean_gallery", "open_plate"),
    "studio": ("view",),
    "config": ("view", "select_vast", "select_offer", "section", "load_profile", "add_profile", "save_profile", "delete_profile", "set_mode", "use_selected_instance", "select_checkpoint", "add_checkpoint", "remove_checkpoint", "set_env_image", "add_env", "remove_env", "save_env", "set_policy", "load_policy", "apply_policy", "reallocate", "set_vast_endpoint", "add_vast", "fetch_vast", "set_vast_image", "make_profile_for_vast", "remove_vast", "save_vast", "set_vast_gpus", "search_offers", "rent_offer", "replace_destroyed", "start_group", "destroy_instance", "set_replace_policy"),
    "settings": ("view", "set_knobs", "toggle_lora", "select_checkpoint", "save"),
    "loras": ("view", "find", "select", "edit_form", "add_lora", "save_edits", "verify_selected", "verify_unverified", "remove_selected"),
    "editor": ("view", "recall", "set_json", "set_prompt", "rebuild_from_config", "rebuild_from_json", "validate", "swap_selected", "move_node"),
    "assist": ("view", "help", "commit"),
    "catalog": ("view", "add", "update_json", "save_meta", "load", "delete"),
    "import": ("view", "set_paste", "fill_knobs", "convert", "fetch_civitai", "clear_import"),
    "history": ("view", "select", "rate", "reuse", "delete"),
    "queue": ("view", "select", "cancel", "retry", "clear_finished"),
    "logs": ("view", "clear", "refresh_salad_logs", "check_salad"),
    "server": ("identity", "status", "attach", "shutdown"),
}

EXPLICIT: dict[str, dict[str, Any]] = {
    "server.identity": {"page": "server", "effect_class": "selection"},
    "server.status": {"page": "server", "effect_class": "selection"},
    "server.attach": {"page": "server", "effect_class": "selection"},
    "server.shutdown": {"page": "server", "effect_class": "provider_op"},
    "tokens.reveal": {"page": "tokens", "caller_scope": "page"},
    "shell.generate": {"page": "shell", "effect_class": "local_store_write", "is_async": True, "mutates_shared_state": True, "result_projection": ("job_id", "operation_id", "profile", "state")},
    "shell.clean_gallery": {"page": "shell", "confirmation_class": "confirm", "effect_class": "provider_op"},
    "config.delete_profile": {"page": "config", "confirmation_class": "confirm", "mutates_shared_state": True},
    "config.reallocate": {"page": "config", "confirmation_class": "confirm", "effect_class": "provider_op"},
    "config.remove_vast": {"page": "config", "confirmation_class": "confirm"},
    "config.rent_offer": {"page": "config", "confirmation_class": "confirm", "effect_class": "spend_destructive"},
    "config.replace_destroyed": {"page": "config", "confirmation_class": "confirm", "effect_class": "spend_destructive"},
    "config.start_group": {"page": "config", "confirmation_class": "confirm", "effect_class": "spend_destructive"},
    "config.destroy_instance": {"page": "config", "confirmation_class": "confirm", "effect_class": "spend_destructive"},
    "config.apply_policy": {"page": "config", "confirmation_class": "confirm", "effect_class": "cloud_config", "mutates_shared_state": True},
    "config.set_replace_policy": {"page": "config", "confirmation_class": "confirm", "effect_class": "cloud_config"},
    "history.delete": {"page": "history", "confirmation_class": "confirm"},
    "loras.remove_selected": {"page": "loras", "confirmation_class": "confirm"},
    "catalog.delete": {"page": "catalog", "confirmation_class": "confirm"},
}

_SPECS: dict[str, ActionSpec] = {}


def build_specs(names: list[tuple[str, tuple[str, ...]]] | None = None) -> dict[str, ActionSpec]:
    specs: dict[str, ActionSpec] = {}
    for page, actions in DEFAULT_PAGE_ACTIONS.items():
        for action in actions:
            name = f"{page}.{action}" if page != "server" else f"server.{action}"
            specs[name] = ActionSpec(name=name, page=page)
    for name, fields in EXPLICIT.items():
        if name in specs:
            data = specs[name].as_dict()
            data.update(fields)
            data["required"] = tuple(data.get("required") or ())
            data["optional"] = tuple(data.get("optional") or ())
            data["result_projection"] = tuple(data.get("result_projection") or ())
            specs[name] = ActionSpec(**data)
        else:
            specs[name] = ActionSpec(name=name, **fields)
    provided = set()
    for name, required in names or []:
        provided.add(name)
        if name in specs:
            data = specs[name].as_dict()
            data["required"] = tuple(required)
            data["optional"] = tuple(data.get("optional") or ())
            data["result_projection"] = tuple(data.get("result_projection") or ())
            specs[name] = ActionSpec(**data)
        else:
            page = name.split(".", 1)[0] if "." in name else ""
            specs[name] = ActionSpec(name=name, page=page, required=tuple(required))
    _SPECS.clear()
    _SPECS.update(specs)
    return dict(specs)


def specs() -> dict[str, ActionSpec]:
    return dict(_SPECS)


def catalogue() -> list[dict[str, Any]]:
    if not _SPECS:
        build_specs()
    return [spec.as_dict() for _, spec in sorted(_SPECS.items())]


def lookup(name: str) -> ActionSpec | None:
    return _SPECS.get(name)
