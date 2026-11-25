# M2 classrooms

Owner: Natalia.

Classroom applications, approvals and timeouts; request availability changes through M1.

The room picker uses D's public room catalogue and submits the selected catalogue ID as `room_id` when mounted inside a form. The booking application and approval workflow are separate work.

- `app/`: application code.
- `preview/`: standalone room-picker preview using the Campus portal stylesheet.
- `migrations/`: module-owned versioned schema changes.
- `seeds/`: idempotent synthetic/reference data, separate from migrations.
- `tests/`: module behavior and database/API tests.

## Try the room picker

Start D using the [local setup guide](../d-shared/README.md). From `Project/`, copy the preview assets into the running local D container:

```powershell
docker compose cp m2-classrooms/app/room-picker.js d:/service/app/static/room-picker.js
Get-ChildItem m2-classrooms/preview -File | ForEach-Object {
  docker compose cp $_.FullName "d:/service/app/static/$($_.Name)"
}
```

Log in with the demo teacher account, then open [the room picker preview](http://127.0.0.1:8000/static/room-picker-preview.html) on that same origin. Selecting a room shows the ID that the form receives.

Run the picker tests from the repository root with Node.js 22:

```powershell
node --test Project/m2-classrooms/tests/room-picker.test.mjs
```
