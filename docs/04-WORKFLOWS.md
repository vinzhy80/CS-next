# 04 — Content workflows

This document defines the intended product workflow. Each stage must be implemented as a real, resumable operation before it is represented as complete in the UI.

## 1. Workspace setup

Create or select a workspace. Establish its DNA, knowledge, references, and relevant social or publishing accounts. The workspace is the durable context for later work.

## 2. Brief and direction

Capture the content objective, audience, intended channel, format, duration, constraints, and desired outcome. Identify missing information rather than silently inventing it.

## 3. Research and reference analysis

Research remains available throughout the workflow. Collect sources, assess their credibility and relevance, record evidence, and distinguish facts from interpretation.

Analyze creator or content references for transferable craft: narrative structure, pacing, visual language, editing patterns, hooks, transitions, and audience framing. Do not copy the original topic or protected expression as a substitute for original development.

## 4. Concept development

Generate and compare concepts against:
- the brief and intended audience;
- workspace DNA;
- available evidence and source quality;
- originality and differentiation;
- feasibility for the requested format and production resources.

The user can choose, revise, or reject proposed concepts.

## 5. Scene and production planning

Develop the selected concept into a structure appropriate to its format. This may include narrative beats, scene/shot plans, voice-over, on-screen text, visual references, asset requirements, and production instructions.

Do not force every content type into a video scene model. The plan must adapt to the chosen output format.

## 6. Production and media preparation

Prepare or import source media, organize assets, and execute production tasks. Editing capabilities may include cut/trim, sequencing, transitions, effects, captions, and speed adjustments where appropriate to the content.

Long-running work must have observable job state and recoverable progress. Failed operations must not silently discard prior outputs.

## 7. Review and quality control

Review the output for:
- factual accuracy and source traceability;
- alignment with workspace DNA and the brief;
- narrative clarity and originality;
- technical media quality;
- captions, text, audio, and format requirements;
- completeness of deliverables.

Findings should identify the issue and a practical correction. The user retains final approval.

## 8. Delivery and publication

Prepare a delivery package containing the approved media and relevant metadata, such as title, description, caption, tags, and platform-specific details where applicable.

Manual export and user-controlled upload are the baseline. Direct publishing through platform APIs is a separate capability that requires explicit integration, permissions, and user authorization.

## Workflow continuity

A user must be able to leave and resume work without losing the workspace, brief, research, plan, selected assets, job status, revisions, or generated outputs. The UI must show which stage is complete, in progress, blocked, or awaiting user approval based on persisted state—not assumptions.
