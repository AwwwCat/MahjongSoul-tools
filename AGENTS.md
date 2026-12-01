# AGENTS.md

This document defines the development, modification, testing, and documentation conventions for AI coding agents and contributors working in this repository. Follow these instructions unless the user explicitly provides different requirements.

## 1. General Principles

1. **Understand before changing**: Inspect the project structure, entry points, configuration files, and relevant modules before making changes. Understand the existing architecture and call relationships. Do not perform broad rewrites without reviewing the affected code.
2. **Preserve the existing design**: Follow the project's current technology stack, naming conventions, coding style, and directory structure. Do not replace frameworks, introduce major dependencies, or refactor unrelated modules without a clear reason.
3. **Keep changes focused**: Modify only the files required to complete the requested task. Avoid unrelated cleanup, formatting, or renaming.
4. **Prioritize maintainability**: Keep code readable and responsibilities well-defined. Avoid duplicated implementations, unnecessary abstractions, and needless complexity.
5. **Confirm high-impact changes**: Explain the impact and obtain the user's confirmation before destructive operations, data deletion, configuration migrations, behavior-changing API modifications, or major architectural changes.
6. **Report results honestly**: Never claim that tests or commands passed unless they were actually run. Clearly report environmental limitations and unverified behavior.

## 2. Code Documentation Requirements

### 2.1 Centralized Documentation Directory

All code-file documentation must be stored in the `interpret/` directory at the project root. Do not place these documentation files next to the source files.

The directory structure inside `interpret/` must mirror the source-code directory structure in the project root. Recreate each source file's path relative to the project root under `interpret/`.

For example, given this project structure:

```text
Project/
├── AGENTS.md
├── main.py
├── camera/
│   ├── camera.cs
│   └── capture/
│       └── frame_processor.cpp
├── utils/
│   └── image_tools.py
└── interpret/
```

The corresponding documentation structure must be:

```text
Project/
└── interpret/
    ├── main_py.md
    ├── camera/
    │   ├── camera_cs.md
    │   └── capture/
    │       └── frame_processor_cpp.md
    └── utils/
        └── image_tools_py.md
```

Rules:

- If a source file is located in the project root, place its documentation file directly in the root of `interpret/`.
- If a source file is located in a subdirectory, recreate the same relative directory under `interpret/`.
- Do not place all documentation files flat in the root of `interpret/`.
- Do not place these code documentation files in another documentation directory.
- Use `interpret/` only for code-logic documentation and, when genuinely useful, a documentation index. Do not store source-code copies, build outputs, or temporary files there.

### 2.2 Documentation File Naming

Every code file must have one corresponding Markdown documentation file named using this format:

`source_filename_extension.md`

Examples:

| Source code file | Documentation path relative to `interpret/` |
|---|---|
| `main.py` | `main_py.md` |
| `camera.cs` | `camera_cs.md` |
| `ImageProcessor.cpp` | `ImageProcessor_cpp.md` |
| `utils.ts` | `utils_ts.md` |
| `MainWindow.xaml.cs` | `MainWindow.xaml_cs.md` |

Preserve the original filename's capitalization and all parts before the final extension. Replace the separator before the final extension with an underscore. For example, `MainWindow.xaml.cs` maps to `MainWindow.xaml_cs.md`.

### 2.3 Documentation Content and Logical Order

Documentation must be based on the actual implementation and describe the code in execution or processing order. Use the following structure as a guideline:

```markdown
# source_filename.ext

## 1. File Responsibilities
Describe the file's purpose, the module it belongs to, and its relationships with other modules.

## 2. Dependencies and Inputs
Describe important imports, dependent classes or functions, input parameters, configuration values, and external data.

## 3. Execution and Processing Flow
Explain the logic step by step in the order it is executed:
1. Initialization and preparation;
2. Data input, loading, or reception;
3. Core processing;
4. Output, display, storage, or transfer of results;
5. Error handling, resource cleanup, and termination.

## 4. Important Classes, Functions, and Variables
Explain the purpose of important classes, functions, methods, and variables, including how they interact.

## 5. Call Relationships
Describe which modules this file calls and which modules call its interfaces.

## 6. Notes and Constraints
Record important constraints, edge cases, thread-safety requirements, resource lifetimes, and performance considerations.
```

Additional requirements:

- Descriptions must match the current code. Never infer implementation details from filenames or comments alone.
- Explain the logic in execution order. Where necessary, distinguish program startup order, function-call order, and event- or callback-driven execution.
- For complex algorithms, explain the main stages, key parameters, and data flow. A line-by-line translation of the source code is not required.
- For GUI, asynchronous, multithreaded, callback-based, or event-driven code, explain what triggers execution and when it occurs.
- Configuration files, resource files, generated files, and pure data files do not require code documentation. Add suitable documentation when their contents are important to understanding the project.
- When adding a code file, create its documentation file in the corresponding location under `interpret/` in the same task. Do not wait for the user to request it.
- Whenever code logic changes, update its corresponding documentation. Also update related documentation when file responsibilities or call relationships change.
- When deleting a code file, review and remove or revise its corresponding documentation under `interpret/` to prevent stale documentation.
- When moving or renaming a code file, move or rename its documentation accordingly so that the directory structure under `interpret/` continues to mirror the source tree.

## 3. Python Environments and Dependency Management

### 3.1 Update `requirements.txt` Whenever a Python Environment Is Set Up

Whenever a Python environment is newly created, downloaded, migrated, or configured for this project, inspect and maintain `requirements.txt` in the project root or the project's established dependency-management location.

- Add all third-party Python packages required to run the project.
- Prefer direct dependencies: packages actually imported by project code or explicitly required at runtime. Do not list Python standard-library modules.
- Use package distribution names recognized by pip, not assumed import names.
- Pin versions when reproducibility or compatibility requires it, for example `numpy==1.26.4`.
- When strict pinning is unnecessary, use reasonable version ranges, for example `opencv-python>=4.8,<5.0`.
- If the project requires a platform-specific or GPU-specific build of PyTorch or another package, document the appropriate installation procedure and supported environment. Do not present a platform-specific command as a universal installation command.
- After environment migration or dependency changes, update `requirements.txt` and check for conflicting or duplicate dependencies.

### 3.2 Installation and Verification

The recommended installation command is:

```bash
python -m pip install -r requirements.txt
```

After adding or changing dependencies, verify the target environment:

```bash
python -m pip check
python -m pip freeze
```

Use `pip freeze` to inspect the environment, but do not blindly copy every installed package into `requirements.txt`. If exact environment reproduction is required, maintain a separate lock file or environment specification.

### 3.3 Environment Documentation

When a project uses multiple Python environments, different operating systems, or specific CUDA/PyTorch combinations, maintain an environment setup document containing at least:

- Python version;
- Operating system and required system dependencies;
- Virtual environment creation and activation instructions;
- Dependency installation commands;
- GPU, CUDA, cuDNN, and PyTorch version requirements, when applicable;
- Known compatibility issues and their solutions.

Never commit machine-specific absolute paths, personal usernames, passwords, access tokens, or other sensitive information.

## 4. Coding Standards

1. **Clear naming**: Use names that accurately communicate the purpose of variables, functions, classes, and modules. Follow the project's established naming conventions.
2. **Single responsibility**: Keep functions and classes focused. Avoid placing large amounts of unrelated logic in one function.
3. **Meaningful comments**: Comment complex algorithms, non-obvious processing, important parameters, and compatibility workarounds. Explain why a decision is made rather than merely repeating what the code does.
4. **Error handling**: Handle operations that may fail, including file I/O, network communication, device connections, external input, and resource allocation. Do not hide errors with overly broad exception handling.
5. **Resource management**: Release file handles, camera devices, database connections, threads, locks, and other system resources appropriately. Prefer context managers or the project's existing resource-management patterns.
6. **Types and interfaces**: Preserve existing type annotations and interface conventions. When changing a public interface, inspect all callers and update them as needed.
7. **Security**: Never hardcode secrets, passwords, or tokens. Do not execute untrusted scripts. Validate external input where appropriate.
8. **Performance**: Avoid unnecessary repeated computation, frequent creation of large objects, and needless data copying. Identify bottlenecks before optimizing. Do not sacrifice correctness for unverified performance gains.

## 5. Workflow for Modifying an Existing Project

For each development task, follow this workflow whenever practical:

1. Inspect the project structure and relevant files. Identify the language, framework, entry points, and execution procedures.
2. Read the code being changed and its corresponding documentation under `interpret/`. Trace relevant call relationships.
3. Identify the requested outcome, affected files, and potential impact on existing functionality.
4. Implement the smallest change that correctly satisfies the request. Avoid unrelated refactoring.
5. Create or update the corresponding Markdown documentation under the mirrored directory in `interpret/` for every affected code file.
6. If the Python environment or dependencies change, update `requirements.txt` and the environment setup documentation.
7. Run tests, static checks, or focused verification commands relevant to the changes.
8. Review the final diff for unintended modifications, debug code, temporary files, and sensitive information.
9. Summarize the changes, affected files, verification results, and unresolved issues for the user.

## 6. Testing and Quality Assurance

- Run existing project tests when relevant. Do not delete or weaken tests merely to make them pass.
- When adding important functionality, add appropriate tests where practical. When fixing a bug, add a regression test that reproduces the issue whenever possible.
- For hardware, GUI, or external-service functionality that cannot be tested automatically, describe the required manual verification steps and limitations.
- After modifications, check syntax, imports, configuration, and critical call paths as appropriate.
- When a test fails, distinguish problems introduced by the current changes from pre-existing project or environment issues. Never conceal failures.
- Do not connect to production hardware, perform real transactions, delete user data, or execute other actions with real-world side effects without authorization.

## 7. File and Directory Management

- Follow the existing project structure. Place new files in directories appropriate to their responsibilities.
- The directory structure under `interpret/` must mirror the source-code directory structure in the project root.
- Do not create multiple redundant README files, configuration files, or dependency manifests.
- Maintain `.gitignore` to prevent virtual environments (such as `.venv/`, `venv/`, and `env/`), caches, build artifacts, logs, temporary files, and local IDE state from being committed unless explicitly required.
- Check that large datasets, model weights, runtime outputs, and personal configuration files are not accidentally added to version control.
- Do not overwrite user-owned files or data. Obtain confirmation before overwriting when necessary.
- Do not move, rename, or delete files unless required by the task or explicitly requested by the user.

## 8. Documentation Maintenance

In addition to code-logic documentation under `interpret/`, maintain the following documents when appropriate for the project:

- `README.md`: Project purpose, feature overview, directory structure, and usage instructions.
- `requirements.txt`: Direct Python dependencies.
- `.gitignore`: Files and directories excluded from version control.
- `CHANGELOG.md`: Important changes between releases, when needed.
- `docs/`: Detailed architecture, environment setup, user guides, and algorithm documentation.

The `interpret/` directory is reserved for code-file logic documentation and should not be mixed with user-facing project documentation. Keep all documentation consistent with the implementation. If documentation conflicts with the current code, treat the current implementation and user-confirmed design requirements as authoritative, then update the documentation.

## 9. Collaboration with the User

- Communicate in the language used by the user. Unless the project has an established language convention, user-facing explanations and project documentation should default to Simplified Chinese.
- When multiple solutions are viable, recommend one and explain the reason for choosing it.
- Clearly state important assumptions, version constraints, and potential risks.
- Do not change explicitly requested functionality, UI design, algorithmic approaches, or technology choices without authorization.
- If the user requests a fix for one specific issue, do not use that task as an opportunity to change unrelated behavior.
- At delivery, identify all created, modified, and deleted files.

## 10. Final Checklist

Before completing a task, verify the following:

- [ ] Relevant code and project conventions have been reviewed.
- [ ] Changes are limited to the user's request; no unrelated modifications were introduced.
- [ ] Every newly created code file has a corresponding `filename_extension.md` under `interpret/`.
- [ ] The directory structure under `interpret/` mirrors the source-code directory structure.
- [ ] Documentation for every modified code file has been updated.
- [ ] Documentation describes the actual logic in execution order.
- [ ] `requirements.txt` has been reviewed and updated whenever the Python environment or dependencies changed.
- [ ] Required environment versions and installation procedures are documented.
- [ ] Relevant tests or verification commands have been run, and results are reported accurately.
- [ ] No secrets, passwords, tokens, personal paths, or unrelated temporary files have been included.
- [ ] The user has been informed of the changes, verification results, and known limitations.

---

**Instruction precedence:** Explicit instructions from the user for the current task take priority over the general conventions in this document. If this file conflicts with a more specific `AGENTS.md` in a subdirectory, follow the more specific directory-level instructions unless doing so would violate an explicit user requirement.
