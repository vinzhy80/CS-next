# CS-next

CS-next is a general-purpose, Android-first Content Studio. It helps people move from an idea or brief to researched, developed, produced, reviewed, and delivered content without making them operate an agent platform or configure infrastructure.

## Product promise

**Open the app, know what to do, and start creating.** Setup should be quiet, progressive, and mostly automatic. A first-time user must be able to start a useful content task before being asked to configure providers, understand runtime internals, or complete a long Workspace form.

CS-next supports many content goals and deliverable types: video, audio, image, animation, carousel, article, document, social copy, and future extensible types. It is not a video-only tool, a fixed wizard, a template factory, or a chatbot with disconnected utilities.

## Start here

1. Read [Product](docs/PRODUCT.md) for product scope and ownership.
2. Read [Experience](docs/EXPERIENCE.md) before designing any screen, onboarding, or setup.
3. Read [Workflows](docs/WORKFLOWS.md) before changing creative or agent behavior.
4. Read [Technical Boundaries](docs/TECHNICAL_BOUNDARIES.md) before changing runtime, provider, Bridge, or persistence.
5. Read [Acceptance](docs/ACCEPTANCE.md) to determine whether a user-visible capability is actually delivered.
6. Read [Delivery](docs/DELIVERY.md) for repository work and evidence rules.

## Architecture at a glance

The Android application is the product. Kotlin/Jetpack Compose owns the user experience and lifecycle. The app-managed private ARM64 Debian-compatible runtime hosts internal services. An authenticated loopback Bridge connects the app to the content engine and agent integration. Workspace and Project data are product-owned. Providers and agent runtimes are replaceable internal capabilities, not user-facing products.

This is an architectural direction, not a claim that every capability is complete. Check source, tests, and current CI evidence before making implementation claims.

## Development

Inspect the current Gradle and Python project configuration before choosing commands or changing toolchain versions. Focused checks are appropriate during implementation. The final applicable checks and product debug APK build must use the exact source revision being reported. Physical-device testing and release signing are not prerequisites for the personal-use debug APK target.

## Repository rule

This repository on `main` is the source of truth for CS-next. If a durable owner decision changes product behavior, update the relevant canonical document here. Do not preserve obsolete documents, competing plans, or stale instructions for historical continuity.
