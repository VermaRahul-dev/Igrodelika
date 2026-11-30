from common.view_model import ViewModelSpec


def test_vm_empty():
    spec = ViewModelSpec.from_dict({})
    assert spec.class_name == ""
    assert spec.fields == {}


def test_vm_short():
    spec = ViewModelSpec.from_dict("PlayerViewModel")
    assert spec.class_name == "PlayerViewModel"
    assert spec.module is None


def test_vm_full():
    spec = ViewModelSpec.from_dict({
        "class": "PlayerViewModel",
        "module": "viewmodels.player",
        "base": "BaseViewModel",
        "fields": {"score": "int", "name": "str"},
        "commands": {"start": "start_game()"},
    })
    assert spec.class_name == "PlayerViewModel"
    assert spec.module == "viewmodels.player"
    assert spec.base == "BaseViewModel"
    assert spec.fields == {"score": "int", "name": "str"}
    assert spec.commands == {"start": "start_game()"}


def test_vm_roundtrip():
    original = {
        "class": "PlayerViewModel",
        "module": "viewmodels.player",
        "fields": {"score": "int"},
    }
    spec = ViewModelSpec.from_dict(original)
    assert spec.to_dict() == original