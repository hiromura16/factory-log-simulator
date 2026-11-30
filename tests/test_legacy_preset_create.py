"""旧プリセットAPIと編集APIが互いに上書きを迂回しないことを検証する。"""

from concurrent.futures import ThreadPoolExecutor

import test_preset_editor as editor
from test_preset_editor import EDITOR, draft, get, match

# Pytestはテストモジュールの属性から再利用するfixtureを登録する。
client = editor.client
bundled = editor.bundled


def test_legacy_create_only_and_preserves_editor_revision(client, bundled):
    """旧POSTでも重複を拒否し、登録後は取り出した版でだけ更新できる。"""
    identity = "legacy-create-only"
    legacy_path = f"/api/presets/{identity}"
    editor_path = f"{EDITOR}/{identity}"
    payload = draft(bundled, "旧APIからの新規登録")
    response = client.post(legacy_path, json=payload["spec"])
    assert response.status_code == 200, response.text
    initial = get(client, editor_path)
    assert response.json() == {"id": identity, "spec": initial["spec"]}
    assert initial["updated_at"]
    assert client.post(legacy_path, json={**payload["spec"], "name": "置換不可"}).status_code == 409
    assert get(client, editor_path) == initial
    assert client.post(EDITOR, json={"id": identity, **payload}).status_code == 409
    updated = client.put(editor_path, json=draft(initial, "確認して上書き"), headers=match(initial))
    assert updated.status_code == 200, updated.text
    assert updated.json()["updated_at"] != initial["updated_at"]
    assert client.put(editor_path, json=payload, headers=match(initial)).status_code == 412


def test_concurrent_legacy_and_editor_create_allow_one_write(client, bundled):
    """旧POSTと編集APIが競合しても、同じIDを作れるのは片方だけ。"""
    identity = "racing-create"
    legacy = draft(bundled, "旧API")
    editor = draft(bundled, "編集API")
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(client.post, f"/api/presets/{identity}", json=legacy["spec"]),
            pool.submit(client.post, EDITOR, json={"id": identity, **editor}),
        ]
        responses = [request.result() for request in requests]
    success = [response for response in responses if response.status_code in {200, 201}]
    assert len(success) == 1 and 409 in [response.status_code for response in responses]
    assert get(client, f"{EDITOR}/{identity}")["spec"]["name"] == success[0].json()["spec"]["name"]
