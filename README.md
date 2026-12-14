# lfx-katonic

Katonic AI agents as a [Langflow](https://github.com/langflow-ai/langflow) Extension Bundle.

It adds a **Katonic Agent** component to Langflow. The component sends a message to an agent published on your Katonic AI platform and returns the agent's answer. The agent runs on your Katonic platform, with its own model, tools, knowledge and guardrails; Langflow is where you wire it into a flow.

> **Status.** Run on 14 December 2026 in Langflow 1.14.0 against a live Katonic platform. The component loads from the installed package, lists the agents the key can see, answers in the Playground, and keeps the conversation within a session. In Tool Mode, a Langflow Agent running on a Katonic model through Langflow's OpenAI Compatible provider called it as a tool and answered from what it returned. Not yet run with several users or under load.

## Install

```bash
pip install lfx-katonic
```

Install it into the same Python environment as Langflow and restart Langflow. The component appears under **Katonic** in the components list.

## Use

1. Add **Katonic Agent** to a flow.
2. Fill in:
   - **Katonic URL**: your Katonic platform address, for example `https://katonic.example.com`.
   - **Katonic API Key**: a key from the Developer Hub with the Chat scope. Add `agents:read` so the agent list can load.
   - **Agent**: click refresh to load your agents and pick one, or type an agent ID.
3. Connect a **Chat Input** to **Message** and **Response** to a **Chat Output**, or use the component as a tool for a Langflow **Agent** (turn on **Tool Mode**).

Each Langflow session keeps its own Katonic conversation, so the agent can use earlier messages in the same chat. A new session starts fresh.

## What to know

- **Text only.** The component sends text and returns the whole answer at once, not word by word.
- **One identity.** Every message reaches Katonic as the owner of the API key. Give that key only the agents the people using the flow may use.
- **Errors are plain.** A wrong key, a missing scope, an unknown agent, a rate limit and a timeout each give a message that says what to check.
- **Katonic models.** To use the language models on your Katonic platform directly, you do not need this bundle. In Langflow's model picker, open **Manage Model Providers**, choose **OpenAI Compatible**, and enter `https://<your Katonic host>/public/v1` with a Katonic key that has the completions and models:read scopes. In our run the picker then showed five of the platform's models.

## Develop

```bash
pip install -e . pytest pytest-asyncio
pytest
```

## Licence

Apache License 2.0. See [LICENSE](LICENSE).
