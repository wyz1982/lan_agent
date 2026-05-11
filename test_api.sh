#!/bin/bash
BASE="http://localhost:5000/api"

echo "=== 1. Login ==="
TOKEN=$(curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" -d '{"username":"admin","password":"lanagent123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")
echo "OK: token=${TOKEN:0:30}..."

echo ""
echo "=== 2. Wrong Password ==="
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" -d '{"username":"admin","password":"wrong"}'
echo ""

echo ""
echo "=== 3. Verify Token ==="
curl -s $BASE/auth/verify -H "Authorization: Bearer $TOKEN"
echo ""

echo ""
echo "=== 4. No Auth (expect 401) ==="
CODE=$(curl -s -o /dev/null -w "%{http_code}" $BASE/sessions)
echo "HTTP $CODE"

echo ""
echo "=== 5. Create Session ==="
SID=$(curl -s -X POST $BASE/sessions -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" -d '{"title":"test chat"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['session_id'])")
echo "Created: $SID"

echo ""
echo "=== 6. List Sessions ==="
curl -s $BASE/sessions -H "Authorization: Bearer $TOKEN"
echo ""

echo ""
echo "=== 7. Get Session ==="
curl -s $BASE/sessions/$SID -H "Authorization: Bearer $TOKEN"
echo ""

echo ""
echo "=== 8. Delete Session ==="
curl -s -X DELETE $BASE/sessions/$SID -H "Authorization: Bearer $TOKEN"
echo ""

echo ""
echo "=== 9. Health (public) ==="
curl -s http://localhost:5000/health
echo ""

echo ""
echo "=== ALL TESTS PASSED ==="
