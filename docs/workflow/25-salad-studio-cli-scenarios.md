# Salad Studio CLI scenarios: auth to Vast.ai render

This guide walks through the full `sacli` workflow with a Vast.ai instance:
authenticate the shared server, store provider keys, find and rent a Vast.ai
offer, wait for it to load, select it, validate a ComfyUI request, and generate
an image. Every command is run from the `salad-studio` checkout root unless
noted otherwise.

Companion reference: [the CLI guide](24-salad-studio-cli.md).

## 0. Start the shared server

The CLI talks to one per-user studio server over loopback HTTP. Start it once
if the page is not already running:

```powershell
python sacli.py server start --json
python sacli.py server status --json
```

`server start` spawns a headless server, waits for its runtime record to
answer `server.identity`, and returns the port and pid. A stale runtime record
from a dead process is removed automatically. `server status` and `doctor`
never spawn a server.

`server attach --json` returns the page URL with the per-run page token.
`server stop --force --json` stops the server; `--drain` asks work to finish
first.

## 1. Authentication

### Static CLI/API key

The first server start creates `~/.config/salad/studio-api-key` (or under
`SACLI_STORE_ROOT`). This is the key the CLI sends as `X-Studio-Token`.

```powershell
python sacli.py auth show --json
```

`auth show` prints the path, source (`SACLI_API_KEY` or `file`), and a
fingerprint, never the raw key.

To set or rotate the key:

```powershell
# stdin or a file; the key never goes on the command line
Get-Content new-key.txt -Raw | python sacli.py auth set --restart --json
python sacli.py auth set --api-key-file new-key.txt --restart --json
```

While a server is running, `auth set` requires `--restart`; without it the
command refuses so the old key is not overwritten while the server still holds
it.

### Provider keys

Provider tokens live in the per-user store at
`~/.config/salad/studio-tokens.json`:

```powershell
python sacli.py call tokens.view --json
```

Each slot (`salad`, `huggingface`, `civitai`, `deepseek`, `vast`) reports
`present` and a masked `hint`; raw values are not returned by the CLI.

Save the Vast.ai key (and the render tokens the image needs):

```powershell
python sacli.py call tokens.save_key --args '{"values":{"vast":"YOUR_VAST_KEY"}}' --json
python sacli.py call tokens.save_key --args '{"values":{"huggingface":"...","civitai":"..."}}' --json
```

Check a key against the provider; the action runs in the background:

```powershell
python sacli.py call tokens.check_keys --args '{"kinds":["vast"]}' --json
# poll until the slot is valid
python sacli.py call tokens.view --json
```

On server startup, a legacy repo `salad_studio/studio-tokens.json` is migrated
once into the per-user store, recorded in `studio-tokens.migrated`, empty slots
are tombstoned, and the legacy plaintext file is removed. Config and Vast.ai
actions read the stored provider keys, so save them here before renting or
generating.

## 2. Find and select a Vast.ai offer

Inspect the current page state, image tags, and existing instance rows:

```powershell
python sacli.py call config.view --json
```

Useful fields in the JSON result:

- `data.state.images.tags` - image tags accepted by `config.rent_offer`
- `data.state.vast.instances` - local instance rows, each with `index`,
  `key`, `endpoint`, `state`, and `active`
- `data.state.vast.offers` - the current offer table rows
- `data.busy` - background actions still running

Search for RTX 5090 offers:

```powershell
python sacli.py call config.search_offers --args '{"gpus":"RTX 5090"}' --json
```

`config.search_offers` is asynchronous and returns `pending: true`. Wait for
`data.busy` to clear and read the offers:

```powershell
do {
  $r = python sacli.py call config.view --json | ConvertFrom-Json
  $busy = $r.data.busy.PSObject.Properties.Name -contains 'search_offers'
  if ($busy) { Start-Sleep -Seconds 2 }
} while ($busy)

$r.data.state.vast.offers
```

Rows are sorted best value first. Select one by its index:

```powershell
python sacli.py call config.select_offer --args '{"index":0}' --json
```

The reply names the selected offer (`RTX 5090 $.../hr, ... Mbps`). Selection is
in the server process; do not restart the server between `select_offer` and
`rent_offer`.

## 3. Rent the instance

Take an image tag from `data.state.images.tags` and write it to a JSON file:

```powershell
Set-Content -Encoding UTF8 rent.json '{"image":"docker.io/vkozyrev0/eldermark-klein:comfy0.35-api1.19.2-prefetch6-klein"}'
```

The rent action is spend-confirmable. Without `--confirm`, the call exits `3`
and returns confirmation tokens; with `--confirm yes` (or `--confirm all`) the
CLI redeems the confirmation over the same shared server:

```powershell
python sacli.py call config.rent_offer --args-file rent.json --confirm yes --json
```

Without auto-confirmation:

```powershell
$reply = python sacli.py call config.rent_offer --args-file rent.json --json | ConvertFrom-Json
$token = $reply.data.confirmations[0].token
python sacli.py call config.rent_offer --args-file rent.json --confirm-token $token --json
```

`rent_offer` runs in the background and can wait up to about five minutes for
the new instance to map an endpoint. A reply or note saying the instance was
created but "has not mapped an endpoint yet" still means the instance exists
and may still be loading. The Vast.ai offer can also disappear between search
and rent (`no_such_ask`); search again and select a currently available offer.

### Wait for the image and endpoint

A new Vast.ai instance first pulls the container image and starts its
services. Refresh the account listing and inspect the row:

```powershell
python sacli.py call config.fetch_vast --json
# wait until data.busy has no fetch_vast
python sacli.py call config.view --json
```

Poll `config.view` until the row has a real `http://` endpoint. Treat a
`#<instance-id>` endpoint as not ready: it has no mapped ComfyUI port yet.

Typical state progression:

```text
id=67897258 actual_status=loading cur_state=running status_msg=<image pull>
id=67897258 actual_status=running endpoint=http://<host>:<port>
```

Notes from live runs:

- Image pulls can take several minutes. Prefer non-China hosts if a host's
  Docker pull stalls; check the Vast.ai console or instance daemon logs rather
  than repeatedly recreating the rent.
- `config.view` only shows rows in the local store; run `config.fetch_vast`
  after renting or when an endpoint maps.
- The row index can include old or destroyed rows. Pick the index of the row
  with the `http://` endpoint you want.

### Select the instance and create a profile

Once the new row has a real endpoint:

```powershell
python sacli.py call config.view --json
# find the new row's index in data.state.vast.instances
python sacli.py call config.select_vast --args '{"index":2}' --json
python sacli.py call config.make_profile_for_vast --json
python sacli.py profile list --json
```

`config.select_vast` marks the row active and selected;
`config.make_profile_for_vast` creates a `vast-...` profile with the row's
endpoint and makes it active. Alternatively point the current form at the
active row and switch to Vast mode:

```powershell
python sacli.py call config.use_selected_instance --json
python sacli.py call config.set_mode --args '{"mode":"vast"}' --json
```

## 4. Validate the request JSON

The Prompt Editor holds the current ComfyUI request. Fetch it and save the JSON
text for the CLI:

```powershell
python -c "import json, subprocess, sys; d=json.loads(subprocess.check_output([sys.executable,'sacli.py','call','editor.view','--json'], text=True)); open('request.json','w',encoding='utf-8').write(((d.get('data') or {}).get('state') or {}).get('json') or '')"
python sacli.py validate --request-file request.json --json
```

`validate` is local and never starts a server. A valid request returns
`{"valid": true, "errors": [], "warnings": []}` with exit `0`; invalid JSON
exits `1`.

## 5. Generate the image

The generate command seeds the Prompt Editor with the request file and runs
`shell.generate` on the active profile:

```powershell
python sacli.py generate --request-file request.json --json
```

`generate` returns a pending action id. Follow progress through the shell state
until `data.shell.gen.busy` is false and read `data.shell.note`:

```powershell
do {
  $r = python sacli.py call shell.view --json | ConvertFrom-Json
  $note = $r.data.shell.note
  Write-Output ("note=" + $note.text + " level=" + $note.level)
  if (-not $r.data.shell.gen.busy) { break }
  Start-Sleep -Seconds 5
} while ($true)
```

A successful render writes a note such as:

```text
Wrote C:\...\art\salad_studio\studio_<timestamp>.jpg
```

A refusal or failure reports `level=error`; inspect the Studio log:

```powershell
python sacli.py call logs.view --json
```

If the request is invalid or the active profile has no usable gateway, the
generate action refuses and sets the shell note; run `validate` and re-check
`config.view`/`profile list` first.

## 6. Queue and durable status

Durable jobs recorded in the per-user SQLite ledger use the queue verbs:

```powershell
python sacli.py queue list --json
python sacli.py queue list --state queued --json
python sacli.py status <job_id> --json
python sacli.py wait <job_id> --timeout 10m --json
python sacli.py queue cancel <job_id> --json
python sacli.py queue retry <job_id> --json
```

`status`, `wait`, `queue list`, and `profile list` read the local ledger/store
without spawning a server.

## 7. Stop billing and rotate keys

Destroy a Vast.ai instance to stop billing:

```powershell
python sacli.py call config.destroy_instance --args '{"row_key":"<row_key from config.view>"}' --confirm yes --json
```

Use the `key` of the row you rented (for an endpoint row this is the
`http://host:port` key); do not use a destroyed row's id. Then refresh:

```powershell
python sacli.py call config.fetch_vast --json
python sacli.py call config.view --json
```

Rotate the static key while the server is running:

```powershell
Get-Content new-key.txt -Raw | python sacli.py auth set --restart --json
```

Stop the shared server when finished:

```powershell
python sacli.py server stop --force --json
```

## Quick command card

```powershell
# server + auth
python sacli.py server start --json
python sacli.py auth show --json
python sacli.py call tokens.view --json
python sacli.py call tokens.save_key --args '{"values":{"vast":"<key>"}}' --json

# Vast.ai
python sacli.py call config.view --json
python sacli.py call config.search_offers --args '{"gpus":"RTX 5090"}' --json
python sacli.py call config.select_offer --args '{"index":0}' --json
python sacli.py call config.rent_offer --args-file rent.json --confirm yes --json
python sacli.py call config.fetch_vast --json
python sacli.py call config.view --json
python sacli.py call config.select_vast --args '{"index":2}' --json
python sacli.py call config.make_profile_for_vast --json

# request + render
python sacli.py validate --request-file request.json --json
python sacli.py generate --request-file request.json --json
python sacli.py call shell.view --json

# cleanup
python sacli.py call config.destroy_instance --args '{"row_key":"<row_key>"}' --confirm yes --json
python sacli.py server stop --force --json
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | action failed or refused |
| 2 | usage or help-topic error |
| 3 | confirmation required |
| 4 | cannot reach or start the server |
| 5 | interrupted or unknown outcome |
| 6 | authentication or API key mismatch |
| 7 | client/server version skew |
| 8 | blocking wait timeout |
| 9 | doctor unhealthy |

Add `--json` to any command for one NDJSON result record with `schema: 1`.
Use `python sacli.py --help --json` or `python sacli.py <verb> --help --json`
for the full command and option catalogue.
