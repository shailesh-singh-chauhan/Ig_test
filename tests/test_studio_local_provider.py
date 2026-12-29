import unittest

from studio.builtin_agents import ROLES, build_local_registry
from studio.providers import OllamaAgent


class LocalProviderTests(unittest.TestCase):
    def test_registry_contains_all_workflow_specialists(self):
        registry = build_local_registry()
        self.assertEqual(set(registry.names()), set(ROLES))
        self.assertEqual(len(registry.names()), 12)

    def test_local_provider_is_zero_cost_and_does_not_require_api_key(self):
        agent = OllamaAgent("scriptwriter")
        self.assertEqual(agent.estimate_cost_usd(None), 0.0)
        self.assertEqual(agent.model, "qwen2.5:7b")
        self.assertEqual(agent.endpoint, "http://127.0.0.1:11434/api/chat")


if __name__ == "__main__":
    unittest.main()
