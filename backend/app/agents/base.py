from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


_MERMAID_DIRECTIVE = re.compile(
    r"\b(?:flowchart|graph)\s+(?:TB|TD|BT|RL|LR)\b"
    r"|\b(?:sequenceDiagram|classDiagram|stateDiagram(?:-v2)?|erDiagram|"
    r"journey|gantt|pie|mindmap|timeline|gitGraph|quadrantChart|requirementDiagram)\b",
    re.IGNORECASE,
)
_MERMAID_FENCE = re.compile(
    r"```[ \t]*(?:mermaid\b)?[ \t]*(?:\r?\n)?([\s\S]*?)```",
    re.IGNORECASE,
)
_FLOWCHART_HEADER = re.compile(
    r"(?i)^(graph|flowchart)\s+(TB|TD|BT|RL|LR)(?:[ \t]+|;[ \t]*)"
)
_FLOWCHART_NODE_LABEL = re.compile(r"(?<![\w])([A-Za-z_][A-Za-z0-9_]*)\s*([\[{])")


@dataclass(frozen=True)
class AgentSpec:
    name: str
    label: str
    description: str
    system_prompt: str
    answer_style: str
    max_tokens: int
    temperature: float
    top_p: float
    repeat_penalty: float
    artifact_type: str | None = None
    artifact_title: str | None = None
    reply_prefix: str = ""

    @property
    def guidance(self) -> str:
        return (
            f"{self.label} specialist. {self.description} "
            f"Style: {self.answer_style}. "
            f"Target length: {self.max_tokens} tokens max."
        ).strip()

    @property
    def prompt_contract(self) -> str:
        if self.name == "diagram":
            return (
                "Return only valid Mermaid source code, without prose, Markdown headings, or code fences. "
                "For flowcharts, start with `flowchart TD` and write each node or edge on its own line. "
                "Use Mermaid arrow syntax such as `-->`, never Unicode arrows. Keep the graph connected, "
                "avoid stray nodes, and do not repeat the diagram declaration."
            )
        if self.name == "document":
            return (
                "Draft a polished markdown document with clear headings and readable sections. "
                "Use short paragraphs, bullet lists where helpful, put headings on their own lines, and leave blank lines between sections."
            )
        if self.name == "summary":
            return (
                "Summarize the content in a structured way: key idea, important details, and takeaways. "
                "Use bullets or headings with each section on its own line and blank lines between sections."
            )
        if self.name == "query":
            return (
                "Answer the question directly and clearly. Prefer a focused answer with 1-4 short paragraphs or bullets."
            )
        return (
            "Ask one clear clarification question. Do not answer the underlying request until it is unambiguous."
        )

    def generation_defaults(self) -> dict[str, Any]:
        return {
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "repeat_penalty": self.repeat_penalty,
        }


_AGENT_NAME_ALIASES = {
    "diagram_generation": "diagram",
    "diagram-agent": "diagram",
    "document_generation": "document",
    "document-agent": "document",
    "summary_generation": "summary",
    "summary-agent": "summary",
    "query-agent": "query",
    "master-agent": "master",
}


def normalize_agent_name(value: str | None) -> str:
    raw = (value or "query").strip().lower()
    raw = _AGENT_NAME_ALIASES.get(raw, raw)
    return raw if raw in {"master", "query", "summary", "diagram", "document"} else "query"


def agent_reply_prefix(spec: AgentSpec) -> str:
    return spec.reply_prefix.strip()


def agent_instruction_block(spec: AgentSpec, routing_reason: str, context: dict[str, Any]) -> str:
    selected_docs = context.get("selected_documents", [])
    doc_names = [doc.get("filename", "") for doc in selected_docs[:6]]
    doc_block = "\n".join(f"- {name}" for name in doc_names) if doc_names else "- None selected"
    return (
        f"Routed specialist: {spec.label}\n"
        f"Routing reason: {routing_reason}\n"
        f"Guidance: {spec.guidance}\n"
        f"Contract: {spec.prompt_contract}\n"
        f"Selected documents:\n{doc_block}"
    )


def _compact_prompt_value(text: str) -> str:
    return " ".join((text or "").split())


def _quote_flowchart_node_labels(source: str) -> str:
    parts = []
    cursor = 0

    while match := _FLOWCHART_NODE_LABEL.search(source, cursor):
        node_id, opening = match.groups()
        closing = "]" if opening == "[" else "}"
        depth = 1
        quoted = False
        end = match.end()

        while end < len(source) and depth:
            char = source[end]
            if char == '"' and (end == 0 or source[end - 1] != "\\"):
                quoted = not quoted
            elif not quoted:
                if char == opening:
                    depth += 1
                elif char == closing:
                    depth -= 1
            end += 1

        if depth:
            cursor = match.end()
            continue

        label = source[match.end():end - 1].strip()
        if label.startswith('"') and label.endswith('"'):
            label = label[1:-1]
        label = (
            label.replace("[", "(")
            .replace("]", ")")
            .replace('"', "&quot;")
            .replace("<--", "←")
            .replace("-->", "→")
        )
        parts.append(source[cursor:match.start()])
        parts.append(f'{node_id}{opening}"{label}"{closing}')
        cursor = end

    parts.append(source[cursor:])
    return "".join(parts)


def extract_mermaid_source(reply: str) -> str | None:
    reply = reply or ""
    diagram = None

    for fence in _MERMAID_FENCE.finditer(reply):
        candidate = fence.group(1)
        directive = _MERMAID_DIRECTIVE.search(candidate)
        if directive:
            diagram = candidate[directive.start():]
            break

    if diagram is None:
        directive = _MERMAID_DIRECTIVE.search(reply)
        if not directive:
            return None
        diagram = reply[directive.start():]

    diagram = diagram.strip()
    if re.match(r"(?i)^(?:graph|flowchart)\s+", diagram):
        diagram = diagram.translate({
            ord("→"): "-->",
            ord("⇒"): "-->",
            ord("⟶"): "-->",
        })
        header = _FLOWCHART_HEADER.match(diagram)
        if header:
            body = diagram[header.end():].strip()
            diagram = f"{header.group(1)} {header.group(2)}"
            if body:
                diagram += f"\n  {body}"

        diagram = _quote_flowchart_node_labels(diagram)
        diagram = re.sub(
            r"(-->\s*([A-Za-z_][A-Za-z0-9_]*))\s+\2(?=\s*--)",
            r"\1\n  \2",
            diagram,
        )
        diagram = re.sub(
            r"(?<=[\]\}])\s+(?=[A-Za-z_][A-Za-z0-9_]*(?:\s*[\[{]|\s*--))",
            "\n  ",
            diagram,
        )
    return diagram.strip()


def build_agent_diagram_source(prompt: str, reply: str, title: str) -> str:
    diagram = extract_mermaid_source(reply)
    if diagram:
        return diagram

    topic = _compact_prompt_value(prompt)[:80] or title
    return (
        "flowchart TD\n"
        f"  A[User request] --> B[{topic}]\n"
        "  B --> C[Selected documents]\n"
        "  C --> D[Grounded output]"
    )


def build_agent_artifact_content(spec: AgentSpec, prompt: str, reply: str, context: dict[str, Any]) -> str:
    prompt = _compact_prompt_value(prompt)
    reply = (reply or "").strip()
    title = spec.artifact_title or spec.label

    if spec.name == "diagram":
        return build_agent_diagram_source(prompt, reply, title)

    if spec.name == "document":
        selected_docs = context.get("selected_documents", [])
        doc_names = [doc.get("filename", "") for doc in selected_docs[:5]]
        source_line = ", ".join(name for name in doc_names if name) or "No session sources attached"
        draft = reply or "No draft text was generated."
        return (
            f"# {title}\n\n"
            f"## Prompt\n{prompt}\n\n"
            f"## Draft\n{draft}\n\n"
            f"## Suggested structure\n"
            f"- Overview\n"
            f"- Key details\n"
            f"- Next steps\n\n"
            f"## Sources\n{source_line}\n"
        )

    if spec.name == "summary":
        return (
            f"# {title}\n\n"
            f"## Key takeaways\n{reply or 'No summary text was generated.'}\n"
        )

    return reply or ""
