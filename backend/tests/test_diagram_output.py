import unittest

from app.agents import get_agent_spec
from app.agents.base import (
    build_agent_artifact_content,
    build_agent_diagram_source,
    extract_mermaid_source,
)


class DiagramOutputTests(unittest.TestCase):
    def test_extracts_and_repairs_inline_mermaid_reply(self):
        reply = (
            "Sure! Here is the diagram: ```mermaid graph TD; "
            "A[Input] → B[Initialize sorted subarray] "
            "B → C[Compare current element]```"
        )

        self.assertEqual(
            extract_mermaid_source(reply),
            "graph TD\n"
            '  A["Input"] --> B["Initialize sorted subarray"]\n'
            '  B --> C["Compare current element"]',
        )

    def test_returns_only_mermaid_source_for_artifact_copy(self):
        reply = "Introductory text.\n```mermaid\nflowchart TD\n  A[Start] --> B[Done]\n```\nExplanation."

        artifact = build_agent_artifact_content(
            get_agent_spec("diagram"),
            "make a simple diagram",
            reply,
            {},
        )

        self.assertEqual(artifact, 'flowchart TD\n  A["Start"] --> B["Done"]')
        self.assertNotIn("```", artifact)
        self.assertNotIn("# Mermaid Draft", artifact)

    def test_repairs_inline_header_diamond_nodes_and_nested_brackets(self):
        reply = (
            "flowchart TD A[Start] --> B[Initialize variables: n, arr]\n"
            "  B --> C{Is there a next element?} C -- Yes --> D[Set i to n-1]\n"
            "  D --> E[Set j to i-1]\n"
            "  E --> F{Is j < 0?} F -- No --> G[F(arr[j]) <-- arr[j]]\n"
            "  G --> H[Decrement j by 1]\n"
            "  H --> I[Repeat until j < 0]\n"
            "  I --> J[Set n = n-1]\n"
            "  J --> K{Is n > 0?} K -- Yes --> L[Go to step C]\n"
            "  L --> M[Return arr]"
        )

        self.assertEqual(
            extract_mermaid_source(reply),
            'flowchart TD\n'
            '  A["Start"] --> B["Initialize variables: n, arr"]\n'
            '  B --> C{"Is there a next element?"}\n'
            '  C -- Yes --> D["Set i to n-1"]\n'
            '  D --> E["Set j to i-1"]\n'
            '  E --> F{"Is j < 0?"}\n'
            '  F -- No --> G["F(arr(j)) ← arr(j)"]\n'
            '  G --> H["Decrement j by 1"]\n'
            '  H --> I["Repeat until j < 0"]\n'
            '  I --> J["Set n = n-1"]\n'
            '  J --> K{"Is n > 0?"}\n'
            '  K -- Yes --> L["Go to step C"]\n'
            '  L --> M["Return arr"]',
        )

    def test_splits_repeated_edge_target_into_next_statement(self):
        reply = (
            'flowchart TD\n'
            '  P["Check item"] --> Q Q --> R["Continue"]'
        )

        self.assertEqual(
            extract_mermaid_source(reply),
            'flowchart TD\n'
            '  P["Check item"] --> Q\n'
            '  Q --> R["Continue"]',
        )

    def test_uses_existing_fallback_when_reply_has_no_mermaid(self):
        source = build_agent_diagram_source("show the workflow", "I cannot draw it.", "Diagram")

        self.assertEqual(
            source,
            "flowchart TD\n"
            "  A[User request] --> B[show the workflow]\n"
            "  B --> C[Selected documents]\n"
            "  C --> D[Grounded output]",
        )


if __name__ == "__main__":
    unittest.main()
