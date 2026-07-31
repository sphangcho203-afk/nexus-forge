import os
from typing import Any
import httpx
from nexus.tools.base import BaseTool, ToolResult
from nexus.permissions.risk import RiskLevel

class WebSearchTool(BaseTool):
    name = "web_search"
    description = "Search the public web through Tavily or Brave using user-provided API keys"
    risk = RiskLevel.NETWORK
    @property
    def schema(self):
        return {"type":"object","properties":{"query":{"type":"string"},"provider":{"enum":["tavily","brave"]},"limit":{"type":"integer"}},"required":["query"]}
    async def run(self, query: str, provider: str = "tavily", limit: int = 5, **_: Any) -> ToolResult:
        limit = max(1, min(limit, 10))
        async with httpx.AsyncClient(timeout=30) as client:
            if provider == "tavily":
                key = os.getenv("TAVILY_API_KEY")
                if not key: return ToolResult(False, "Missing TAVILY_API_KEY")
                response = await client.post("https://api.tavily.com/search", json={"api_key":key,"query":query,"max_results":limit,"search_depth":"basic"})
                if response.is_error: return ToolResult(False, f"Tavily HTTP {response.status_code}")
                rows = response.json().get("results", [])
                output = "\n\n".join(f"{r.get('title','')}\n{r.get('url','')}\n{r.get('content','')[:500]}" for r in rows)
            elif provider == "brave":
                key = os.getenv("BRAVE_SEARCH_API_KEY")
                if not key: return ToolResult(False, "Missing BRAVE_SEARCH_API_KEY")
                response = await client.get("https://api.search.brave.com/res/v1/web/search", params={"q":query,"count":limit}, headers={"X-Subscription-Token":key,"Accept":"application/json"})
                if response.is_error: return ToolResult(False, f"Brave HTTP {response.status_code}")
                rows = response.json().get("web", {}).get("results", [])
                output = "\n\n".join(f"{r.get('title','')}\n{r.get('url','')}\n{r.get('description','')[:500]}" for r in rows)
            else:
                return ToolResult(False, f"Unsupported search provider: {provider}")
        return ToolResult(True, output, {"provider":provider,"count":len(rows)})
