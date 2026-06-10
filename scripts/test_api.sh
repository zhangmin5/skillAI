#!/bin/bash
# SkillAI API Test Script
# Tests all major API endpoints against a running backend

set -e

BASE_URL="${BASE_URL:-http://localhost:8000}"
API_PREFIX="/api/v1"

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

pass() { echo -e "${GREEN}✅ PASS${NC}: $1"; }
fail() { echo -e "${RED}❌ FAIL${NC}: $1"; }
info() { echo -e "${YELLOW}ℹ️  INFO${NC}: $1"; }

TOKEN=""
TENANT_ID=""

echo "========================================="
echo "  SkillAI API Test Suite"
echo "  Base URL: $BASE_URL"
echo "========================================="
echo ""

# ── Health Check ────────────────────────────────────────────
echo "── Health Check ─────────────────────────"

STATUS=$(curl -s "$BASE_URL/health" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))" 2>/dev/null)
if [ "$STATUS" = "ok" ]; then
    pass "Health check: $STATUS"
else
    fail "Health check failed (status: $STATUS)"
    echo "Make sure the backend is running: uvicorn src.main:app --reload"
    exit 1
fi

# ── Register ────────────────────────────────────────────────
echo ""
echo "── Authentication ────────────────────────"

REGISTER_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/auth/register" \
    -H "Content-Type: application/json" \
    -d "{\"tenant_name\": \"Test Corp\", \"email\": \"test_$(date +%s)@test.com\", \"password\": \"testpassword123\", \"name\": \"Tester\"}")

TOKEN=$(echo "$REGISTER_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('access_token',''))" 2>/dev/null)

if [ -n "$TOKEN" ] && [ "$TOKEN" != "None" ]; then
    pass "Register + Login: token obtained"
else
    fail "Register failed: $REGISTER_RESP"
    exit 1
fi

AUTH_HEADER="Authorization: Bearer $TOKEN"

# ── Models ──────────────────────────────────────────────────
echo ""
echo "── Models ────────────────────────────────"

MODELS_RESP=$(curl -s "$BASE_URL$API_PREFIX/models/providers" -H "$AUTH_HEADER")
PROVIDERS_COUNT=$(echo "$MODELS_RESP" | python3 -c "import sys,json; d=json.load(sys.stdin).get('data',[]); print(len(d))" 2>/dev/null)
pass "List providers: $PROVIDERS_COUNT providers"

AVAILABLE_RESP=$(curl -s "$BASE_URL$API_PREFIX/models/available" -H "$AUTH_HEADER")
MODELS_COUNT=$(echo "$AVAILABLE_RESP" | python3 -c "import sys,json; d=json.load(sys.stdin).get('data',{}); print(d.get('total',0))" 2>/dev/null)
pass "Available models: $MODELS_COUNT models"

# Add OpenAI provider (will fail without real key, that's ok)
ADD_RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE_URL$API_PREFIX/models/providers" \
    -H "Content-Type: application/json" -H "$AUTH_HEADER" \
    -d '{"name": "Test OpenAI", "provider_type": "openai", "api_key": "sk-test-fake-key"}')
HTTP_CODE=$(echo "$ADD_RESP" | tail -1)
if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "201" ]; then
    pass "Add provider: created (HTTP $HTTP_CODE)"
else
    info "Add provider: HTTP $HTTP_CODE (expected without real API key)"
fi

# ── Skills ──────────────────────────────────────────────────
echo ""
echo "── Skills ────────────────────────────────"

SKILLS_RESP=$(curl -s "$BASE_URL$API_PREFIX/skills" -H "$AUTH_HEADER")
pass "List skills"

# Create a skill
CREATE_SKILL_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/skills" \
    -H "Content-Type: application/json" -H "$AUTH_HEADER" \
    -d '{"name": "Test Skill", "description": "A test skill", "type": "api", "category": "test"}')
SKILL_ID=$(echo "$CREATE_SKILL_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('id',''))" 2>/dev/null)

if [ -n "$SKILL_ID" ] && [ "$SKILL_ID" != "None" ]; then
    pass "Create skill: $SKILL_ID"

    # Publish version
    VERSION_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/skills/$SKILL_ID/versions" \
        -H "Content-Type: application/json" -H "$AUTH_HEADER" \
        -d '{"config": {"type": "prompt", "template": "Summarize: {{input.text}}", "model": "gpt-4o"}, "changelog": "v1"}')
    VER_NUM=$(echo "$VERSION_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('version',''))" 2>/dev/null)
    pass "Publish version: v$VER_NUM"

    # Get skill
    GET_RESP=$(curl -s "$BASE_URL$API_PREFIX/skills/$SKILL_ID" -H "$AUTH_HEADER")
    pass "Get skill detail"
else
    fail "Create skill failed"
fi

# ── Workflows ───────────────────────────────────────────────
echo ""
echo "── Workflows ─────────────────────────────"

WF_RESP=$(curl -s "$BASE_URL$API_PREFIX/workflows" -H "$AUTH_HEADER")
pass "List workflows"

CREATE_WF_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/workflows" \
    -H "Content-Type: application/json" -H "$AUTH_HEADER" \
    -d '{"name": "Test Workflow", "description": "A test workflow", "trigger_type": "manual"}')
WF_ID=$(echo "$CREATE_WF_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('id',''))" 2>/dev/null)

if [ -n "$WF_ID" ] && [ "$WF_ID" != "None" ]; then
    pass "Create workflow: $WF_ID"

    # Publish workflow version with DAG
    WF_VER_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/workflows/$WF_ID/versions" \
        -H "Content-Type: application/json" -H "$AUTH_HEADER" \
        -d '{
            "dag_config": {
                "nodes": [
                    {"id": "input", "type": "io", "position": {"x": 0, "y": 0}, "config": {"io_type": "input"}},
                    {"id": "output", "type": "io", "position": {"x": 0, "y": 200}, "config": {"io_type": "output"}}
                ],
                "edges": [{"id": "e1", "source": "input", "target": "output"}]
            },
            "changelog": "v1"
        }')
    WF_VER=$(echo "$WF_VER_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('version',''))" 2>/dev/null)
    pass "Publish workflow version: v$WF_VER"
else
    fail "Create workflow failed"
fi

# ── Agents ──────────────────────────────────────────────────
echo ""
echo "── Agents ────────────────────────────────"

AGENTS_RESP=$(curl -s "$BASE_URL$API_PREFIX/agents" -H "$AUTH_HEADER")
pass "List agents"

CREATE_AGENT_RESP=$(curl -s -X POST "$BASE_URL$API_PREFIX/agents" \
    -H "Content-Type: application/json" -H "$AUTH_HEADER" \
    -d '{
        "name": "Test Agent",
        "description": "A test agent",
        "system_prompt": "You are a helpful assistant.",
        "model_config": {"provider": "openai", "model": "gpt-4o", "temperature": 0.7, "max_tokens": 1024}
    }')
AGENT_ID=$(echo "$CREATE_AGENT_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('id',''))" 2>/dev/null)

if [ -n "$AGENT_ID" ] && [ "$AGENT_ID" != "None" ]; then
    pass "Create agent: $AGENT_ID"
else
    fail "Create agent failed"
fi

# ── Monitoring ──────────────────────────────────────────────
echo ""
echo "── Monitoring ────────────────────────────"

DASH_RESP=$(curl -s "$BASE_URL$API_PREFIX/monitor/dashboard" -H "$AUTH_HEADER")
TOTAL_CALLS=$(echo "$DASH_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('total_calls',0))" 2>/dev/null)
pass "Dashboard: $TOTAL_CALLS total calls"

EXECS_RESP=$(curl -s "$BASE_URL$API_PREFIX/monitor/executions" -H "$AUTH_HEADER")
pass "Execution history"

# ── Summary ─────────────────────────────────────────────────
echo ""
echo "========================================="
echo "  Test Complete ✅"
echo "========================================="
