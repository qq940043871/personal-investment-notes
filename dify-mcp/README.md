# Dify MCP Server

MCP server that wraps Dify Console API for DSL import/export, enabling CI/CD automation of Dify workflow apps.

## Tools

| Tool | Description |
|---|---|
| `dify_list_apps` | List all apps on the Dify instance |
| `dify_import_dsl` | Import DSL YAML string to create a new app |
| `dify_import_from_file` | Import DSL YAML from a file path |
| `dify_export_dsl` | Export an app's DSL as YAML string |
| `dify_update_dsl` | Update an existing app's workflow DSL |
| `dify_delete_app` | Delete an app by ID |

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
export DIFY_HOST="http://your-dify-host:3000"
export DIFY_API_KEY="your-console-api-key"
```

Get the API key from Dify: **Settings → API Keys → Create**

### 3. Run the server

```bash
python server.py
```

The server starts a stdio MCP server. It can be used by any MCP-compatible client (Claude, Cursor, etc.).

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Deploy Dify Workflow

on:
  push:
    paths:
      - 'dify/**.yml'

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: pip install -r dify-mcp/requirements.txt

      - name: Import DSL to Dify
        env:
          DIFY_HOST: ${{ secrets.DIFY_HOST }}
          DIFY_API_KEY: ${{ secrets.DIFY_API_KEY }}
        run: |
          python -c "
          import sys; sys.path.insert(0, 'dify-mcp')
          from dify_client import DifyClient
          client = DifyClient()
          yaml_content = open('dify/my-workflow.yml', encoding='utf-8').read()
          result = client.import_dsl(dsl_yaml=yaml_content)
          print(f\"Imported: {result['app_name']} (id={result['app_id']})\")
          "
```

### GitLab CI Example

```yaml
deploy_dify:
  stage: deploy
  image: python:3.11
  script:
    - pip install -r dify-mcp/requirements.txt
    - python -c "
        import sys; sys.path.insert(0, 'dify-mcp')
        from dify_client import DifyClient
        client = DifyClient()
        yaml_content = open('dify/my-workflow.yml', encoding='utf-8').read()
        result = client.import_dsl(dsl_yaml=yaml_content)
        print(f\"Imported: {result['app_name']} (id={result['app_id']})\")
      "
  variables:
    DIFY_HOST: "https://dify.example.com"
    DIFY_API_KEY: $DIFY_API_KEY
  only:
    - main
```

### MCP Client Configuration (e.g., Claude Desktop)

```json
{
  "mcpServers": {
    "dify": {
      "command": "python",
      "args": ["/path/to/dify-mcp/server.py"],
      "env": {
        "DIFY_HOST": "http://localhost:3000",
        "DIFY_API_KEY": "your-key"
      }
    }
  }
}
```

## Project Structure

```
dify-mcp/
├── server.py          # FastMCP server with 6 tools
├── dify_client.py     # Dify Console API client
├── requirements.txt   # mcp, requests
└── README.md          # This file
```

## API Reference (Dify Console API)

| Endpoint | Method | Description |
|---|---|---|
| `/console/api/apps` | GET | List apps |
| `/console/api/apps/{id}` | GET | Get app details |
| `/console/api/apps/{id}` | DELETE | Delete app |
| `/console/api/apps/import` | POST | Import DSL YAML |
| `/console/api/apps/{id}/export` | GET | Export DSL YAML |

> **Note:** Dify Console API endpoints may vary by version. Verify against your Dify instance's API docs (typically at `http://your-dify-host:3000/console/api`).
