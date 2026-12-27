#!/bin/sh
# Set on GitHub who can publish something on npm. Once, before the first release that goes there by itself:
#
#     sh tools/protect-releases.sh --dry-run    prints what it would send, and sends nothing
#     sh tools/protect-releases.sh              sets it. It needs `gh`, signed in as an owner of the repository
#
# 1. The environment `npm` is open for tags like v0.1.7 only.
# 2. Only an owner can make such a tag, move it or delete it. One that is there already has to have a release by whoever runs this:
#    somebody else could have put it there before.
#
# npm has to know the environment as well, or it takes the package from any branch. That is the word `--env npm`, once, on the day of
# the first release:
#
#     npx npm@11.21.3 trust github open-maker --file npm.yml --repo afterlight-engineering/open-maker --env npm --allow-publish
#
# Nobody has to press anything for a release because of this. It touches no other rule, and can run again.
set -eu
repo=afterlight-engineering/open-maker
name="versions: only an owner makes them"
only_some='{ "deployment_branch_policy": { "protected_branches": false, "custom_branch_policies": true } }'
versions='{ "name": "v*", "type": "tag" }'
# 5 is the role "admin" of a repository.
rule='{
  "name": "'$name'",
  "target": "tag",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/tags/v*"], "exclude": [] } },
  "bypass_actors": [{ "actor_type": "RepositoryRole", "actor_id": 5, "bypass_mode": "always" }],
  "rules": [{ "type": "creation" }, { "type": "update" }, { "type": "deletion" }]
}'

case "${1:-}" in
  '') ;;
  --dry-run)
    printf 'It would send this to %s:\n\nThe environment npm:\n%s\n\nWhat it is open for:\n%s\n\nThe rule for tags:\n%s\n\nNothing was sent.\n' "$repo" "$only_some" "$versions" "$rule"
    exit ;;
  *) echo "It knows only --dry-run." >&2; exit 1 ;;
esac

send() { printf '%s' "$3" | gh api --method "$1" "repos/$repo/$2" --input - --silent; }
open_for() { gh api "repos/$repo/environments/npm/deployment-branch-policies" --jq '.branch_policies[] | "\(.type) \(.name)"'; }

id=$(gh api --paginate "repos/$repo/rulesets?includes_parents=false" --jq ".[] | select(.name == \"$name\") | .id")
if [ -n "$id" ]; then send PUT "rulesets/$id" "$rule"; else send POST rulesets "$rule"; fi
send PUT environments/npm "$only_some"
[ -n "$(open_for)" ] || send POST environments/npm/deployment-branch-policies "$versions"
now=$(open_for)
[ "$now" = "tag v*" ] || { printf 'The environment npm is open for something else as well. Look at it in the settings of the repository:\n%s\n' "$now" >&2; exit 1; }

# After the rule, so that nothing comes in between.
me=$(gh api user --jq .login)
released=$(gh api --paginate "repos/$repo/releases" --jq ".[] | select(.draft == false and .author.login == \"$me\") | .tag_name")
there=$(gh api --paginate "repos/$repo/git/matching-refs/tags/v" --jq '.[].ref | ltrimstr("refs/tags/")')
for tag in $there; do
  printf '%s\n' "$released" | grep -qxF -- "$tag" || { echo "It is set, but the tag $tag has no release by $me, so somebody else may have put it there. Look at it before npm may take anything from here." >&2; exit 1; }
done
echo "Set. Only an owner can make a tag like v0.1.7, and the environment npm is open for nothing else."
