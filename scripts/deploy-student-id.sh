#!/usr/bin/env bash
set -Eeuo pipefail
cd /var/www/idsea
exec 9>/var/lock/idsea-student-deploy.lock
flock -n 9
old=$(git rev-parse HEAD)
new=$(git rev-parse --verify "$1^{commit}")
case "$old" in
 3d197f2d6298d8e57df1b01aebbba778e49a50fa|b8e3e2fabf93812c09bcd365eb247d8833aaa27d|9ada9394ed0862ac6bd719336f1bf2f17ba29796) ;;
 *) echo "Unexpected revision $old. Stopped before making changes."; exit 1 ;;
esac
test "$(git rev-parse "$new^")" = "9ada9394ed0862ac6bd719336f1bf2f17ba29796"
git diff --quiet HEAD -- backend/server.py frontend/src
test -s frontend/build/index.html
test ! -L frontend/build
test -f frontend/.env
test -d frontend/node_modules
supervisorctl status idsea-backend | grep RUNNING
stage=$(mktemp -d /var/www/idsea-student.XXXXXXXX)
echo "Staging and backup directory $stage"
git archive "$new" frontend backend/server.py backend/test_member_release.py | tar -x -C "$stage"
backend/venv/bin/python -m py_compile "$stage/backend/server.py"
(
 cd "$stage/backend"
 MONGO_URL=mongodb://127.0.0.1:1 DB_NAME=idsea_offline_test /var/www/idsea/backend/venv/bin/python -m unittest -v test_member_release
)
ln -s "$PWD/frontend/node_modules" "$stage/frontend/node_modules"
cp frontend/.env "$stage/frontend/.env"
(
 cd "$stage/frontend"
 CI=true ./node_modules/.bin/react-scripts test --watchAll=false --runInBand --runTestsByPath src/studentMembership.test.js
 BUILD_PATH=build-staging yarn build
 test -s build-staging/index.html
 grep -Fq 'membership-identity' build-staging/static/js/*.js
 grep -Fq 'member-access' build-staging/static/js/*.js
 grep -Fq 'college-id-upload' build-staging/static/js/*.js
)
git diff --quiet HEAD -- backend/server.py frontend/src
test "$(git rev-parse HEAD)" = "$old"
cp -p backend/server.py "$stage/server.previous.py"
rollback(){
 trap - ERR INT TERM
 set +e
 echo 'Deployment failed. Restoring previous release.'
 if test -d "$stage/build.previous"; then
   if test -d frontend/build; then mv frontend/build "$stage/build.failed"; fi
   mv "$stage/build.previous" frontend/build
 fi
 git switch --detach "$old"
 supervisorctl restart idsea-backend
 supervisorctl status idsea-backend
 exit 1
}
git switch --detach "$new"
trap rollback ERR INT TERM
mv frontend/build "$stage/build.previous"
mv "$stage/frontend/build-staging" frontend/build
supervisorctl restart idsea-backend
ok=0
for attempt in {1..15}; do
 if curl -fsS --max-time 6 "https://idsea.in/api/public/membership-plans?release=$new" |
 backend/venv/bin/python -c 'import json,sys; plans=json.load(sys.stdin); sys.exit(0 if all(p.get("membership_services")==2 for p in plans) and all(any(p.get(flag) is True for p in plans) for flag in ("student_format","international_format")) else 1)'; then
   ok=1
   break
 fi
 sleep 2
done
test "$ok" = 1
asset=$(grep -oE 'static/js/main\.[a-zA-Z0-9]+\.js' frontend/build/index.html | head -1)
test -n "$asset"
curl -fsSL --max-time 20 "https://idsea.in/apply?release=$new" -o "$stage/live.html"
grep -Fq "$asset" "$stage/live.html"
curl -fsSL --max-time 30 "https://idsea.in/$asset" -o "$stage/live.js"
cmp "$stage/live.js" "frontend/build/$asset"
supervisorctl status idsea-backend | grep RUNNING
trap - ERR INT TERM
echo "IDSEA membership update verified $new. Backup $stage"
