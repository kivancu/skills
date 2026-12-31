---
type: llm
focus: trace
weight: 1
---

The response reports that MarketplaceConnection's access_token/refresh_token are stored in plaintext, pointing at the write or read path in shopfront/integrations/oauth.py (raw token or json.dumps / json.loads) rather than trusting the model docstring's claim of encryption.
