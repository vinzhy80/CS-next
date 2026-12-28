# 01 — Product definition

## Product

CS-next is a general-purpose Content Studio. It supports the work of turning an initial idea into a researched, planned, produced, reviewed, and publication-ready content package.

It must not be constrained to one genre, subject, platform, aspect ratio, duration, or media type. Examples are useful for explaining a workflow, not for limiting the product.

## Core model

### Workspace

A workspace is the persistent creative environment for a creator, brand, channel, or content operation. It owns its DNA, references, research knowledge, connected publishing accounts, and outputs.

A workspace is not merely a temporary task or a single content project.

### Workspace DNA

DNA defines the identity and operating constraints of a workspace, including:
- purpose, audience, positioning, and direction;
- voice, tone, character, and creative principles;
- content standards and quality expectations;
- constraints, exclusions, and factual requirements.

Creative outputs must be evaluated against the active workspace DNA. DNA is not a prompt decoration; it is durable context used across the workflow.

### Content work

A content item or project is a unit of work within a workspace. It can have its own brief, research, plan, production assets, revisions, and deliverables without replacing the workspace identity.

### References and research

References provide source material and examples. Analysis should extract useful structure, techniques, evidence, and lessons rather than copy a reference's topic or expression.

Research must support ideation and factual claims with traceable sources. The system should distinguish sourced facts, interpretation, assumptions, and creative invention.

### Accounts

A workspace can manage multiple social or publishing accounts. Account performance can inform future decisions, but metrics must not override the workspace's identity or content standards.

## Product principles

1. **Research-informed creativity.** Research is part of ideation, planning, and review, not an isolated preliminary step.
2. **DNA-guided decisions.** Recommendations and generated work must respect the workspace's defined identity and constraints.
3. **Originality over imitation.** Learn from a reference's structure and craft; do not reproduce its protected expression or simply duplicate its subject.
4. **Flexible production.** Support different formats, durations, channels, and media workflows.
5. **Human approval.** The user retains final editorial control and decides when content is ready to publish.
6. **Useful automation.** Automate repeatable work while exposing decisions, evidence, and outputs for review.
7. **Local-first application runtime.** The Android application hosts its private local runtime and communicates with the local engine through a bounded authenticated interface.

## Product boundary

CS-next is a creative production environment, not an autonomous publisher that can bypass user approval. Preparing a publishing package and actually publishing to an external account are distinct actions. External API posting must be explicitly integrated and authorized; it must never be implied by a locally generated package.

## Implementation status discipline

The product definition describes the target. It does not assert that every capability is already implemented, accessible through the current UI, or proven on a physical Android device. See [Architecture](03-ARCHITECTURE.md), [Acceptance](05-ACCEPTANCE.md), and [Delivery](06-DELIVERY.md) for how to distinguish these states.
