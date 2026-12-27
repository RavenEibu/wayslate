# Storage connector drivers

`storage_connector_drivers.py` shows how a program can write to storage of your own only after a person approved the exact bytes. It has two drivers for the [storage connector contract](../../core/STORAGE_CONNECTORS.md):

| Driver | `backend_type` in the manifest |
|---|---|
| `LocalFsConnector` | `local_fs`, `obsidian_vault`, or a checked-out `git` folder |
| `WebDavConnector` | `nextcloud_webdav`, and other WebDAV servers |

It is an example. No package carries it, no `wayslate` command uses it, and it is not a sync service. Until `0.26.0` it was part of `tools/storage_connector.py`. That file still checks the manifest, and `wayslate doctor FOLDER` runs it.

## Try it

Run it from a checkout of Wayslate. A copy somewhere else needs the `tools/` folder of a checkout in `PYTHONPATH`.

```python
import json
import sys

sys.path.append("examples/storage-connector")
from storage_connector_drivers import open_connector

connector = open_connector(json.load(open("storage-connector.json", encoding="utf-8")))
print(connector.list())
print(connector.stage_proposal("update-01.md", "# Context\nNew text.\n"))
```

A person then approves that proposal in a terminal, outside any agent session. `reject` takes the same arguments:

```sh
python3 examples/storage-connector/storage_connector_drivers.py approve storage-connector.json update-01.md context.md
```

The approval works once, for these exact bytes and this revision of the target, and it ends after five minutes. `connector.commit_approved("update-01.md", "context.md", expected_revision=...)` uses it. `expected_revision` is what `connector.stat_revision("context.md")["revision"]` returned.

The manifest needs `write_policy: "approved_apply"` for a write, and `capabilities.offline_cache: true` for `sync_cache`. The limits of an approval are in [the guide](../../core/STORAGE_CONNECTORS.md#reference-drivers-an-example).
