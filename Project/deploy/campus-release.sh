#!/usr/bin/env bash
set -euo pipefail

environment=$1
operation=$2
release_ref=$3
[[ $environment == test || $environment == production ]]
[[ $operation == deploy || $operation == rollback ]]
[[ $environment == production || $operation == deploy ]]
[[ -n $release_ref ]]
: "${CAMPUS_DEPLOY_ROOT:?Set the host-managed deployment directory}"
[[ $CAMPUS_DEPLOY_ROOT == /* && $CAMPUS_DEPLOY_ROOT != / ]]
state_dir="$CAMPUS_DEPLOY_ROOT/$environment"
test -r "$state_dir/campus.env"

umask 077
exec 9>"$state_dir/deploy.lock"
flock 9
sha=$(git rev-parse 'HEAD^{commit}')
export CAMPUS_IMAGE_TAG="$environment-$sha"

releases_dir="$state_dir/releases"
release_dir="$releases_dir/$sha"
mkdir -p "$releases_dir"
if [[ $operation == rollback ]]; then
  # Restore only an application version that previously reached readiness on this host.
  test -f "$release_dir/deployed"
elif [[ ! -d $release_dir ]]; then
  staging=$(mktemp -d "$releases_dir/.stage.XXXXXXXX")
  # Release files are code mounted into containers (e.g. Postgres init scripts), not secrets.
  (umask 022 && git archive "$sha" Project | tar -x -C "$staging")
  mv -- "$staging" "$release_dir"
fi

cd "$release_dir/Project"
compose=(
  docker compose -p "campus-$environment"
  --env-file "$state_dir/campus.env"
  -f compose.yaml -f deploy/compose.m2.yaml
)
if [[ $environment == production ]]; then
  : "${CAMPUS_PUBLIC_ORIGIN:?Set the public HTTPS origin}"
  [[ $CAMPUS_PUBLIC_ORIGIN == https://* ]]
  export D_SEED_PASSWORD=unused-in-production
  compose+=(-f deploy/compose.production.yaml)
  if [[ -f deploy/compose.smtp.yaml && -f $state_dir/smtp.json ]]; then
    export CAMPUS_SMTP_CONFIG_PATH="$state_dir/smtp.json"
    compose+=(-f deploy/compose.smtp.yaml)
  fi
fi
"${compose[@]}" config --quiet
if [[ -f $release_dir/deployed ]]; then
  for module in d m1 m2 m3; do
    docker image inspect "campus-local-$module:$CAMPUS_IMAGE_TAG" >/dev/null
  done
else
  "${compose[@]}" build d m1 m2 m3
fi

printf '%s %s %s\n' "$operation" "$release_ref" "$sha" > "$state_dir/pending"
if [[ $operation == rollback ]]; then
  # Prior application code must be compatible with the live database.
  "${compose[@]}" up -d --no-build --pull never --no-deps --wait --wait-timeout 120 d m1 m2 m3
else
  # Quiesce the stack before migrations. Start the applications after their migrations.
  "${compose[@]}" stop d m1 m2 m3
  "${compose[@]}" up -d --no-build --wait --wait-timeout 180 d m1 m2 m3
fi

timestamp=$(date -u +%FT%TZ)
printf '%s %s\n' "$release_ref" "$sha" > "$release_dir/deployed"
printf '%s %s %s\n' "$release_ref" "$sha" "$timestamp" > "$state_dir/current.new"
mv -f -- "$state_dir/current.new" "$state_dir/current"
printf '%s %s %s %s\n' "$timestamp" "$operation" "$release_ref" "$sha" >> "$state_dir/history"
rm -f -- "$state_dir/pending"
