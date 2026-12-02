---
name: create-ts-cli
description: Create a lightweight TypeScript CLI tool using tsx and commander
---

# Create TypeScript CLI Tool

This skill helps you create a lightweight TypeScript CLI tool that doesn't require a compilation step, using `tsx` for execution and `commander` for argument parsing.

## Prerequisites

Ensure the user's environment has the following installed:
-   **Node.js** (v18+)
-   **pnpm** (Recommended, enabled via `corepack enable`)

## Files to Create

You will need to create the following files in the user's target directory. Use the templates provided in the `resources` directory of this skill.

### 1. Initialize Project Directory

Ensure the target directory exists. If not, create it.

```bash
mkdir -p <target_directory>
```

### 2. Create `.gitignore`

Create a standard `.gitignore` file to exclude unnecessary files like `node_modules` and build artifacts.

**Template Location:** `resources/.gitignore`

**Action:**
1.  Read the content of `resources/.gitignore`.
2.  Write it to `<target_directory>/.gitignore`.

### 3. Create `package.json`

Create a `package.json` file to manage dependencies.

**Template Location:** `resources/package.json`

**Action:**
1.  Read the content of `resources/package.json`.
2.  Write it to `<target_directory>/package.json`.

### 4. Create `cli` Entry Script

Create the executable script.

**Template Location:** `resources/cli`

**Action:**
1.  Read the content of `resources/cli`.
2.  Write it to `<target_directory>/cli`.
3.  Make the script executable:
    ```bash
    chmod +x <target_directory>/cli
    ```

### 5. Create `README.md`

Create a basic documentation file.

**Template Location:** `resources/README.md`

**Action:**
1.  Read the content of `resources/README.md`.
2.  Write it to `<target_directory>/README.md`.




### 6. Create `src/hello.ts` (Example Module)

Create a sample module to demonstrate project structure.

**Template Location:** `resources/src/hello.ts`

**Action:**
1.  Ensure the `src` directory exists:
    ```bash
    mkdir -p <target_directory>/src
    ```
2.  Read the content of `resources/src/hello.ts`.
3.  Write it to `<target_directory>/src/hello.ts`.

### 7. Install Dependencies

Instruct the user or run the command to install dependencies.

```bash
cd <target_directory>
pnpm install
```

## Integration with Existing Projects

If the user wants to convert an existing open-source project into a CLI:

1.  **Analyze `package.json`**:
    -   Read the source project's `package.json`.
    -   Merge its `dependencies` and `devDependencies` into the new `package.json`.
    -   Ensure `commander` and `tsx` are still present.

2.  **Migrate Logic to `src/`**:
    -   Copy the source project's logic files into the `src/` directory.
    -   Refactor `cli` to import functions from `src/` instead of writing logic directly in the `action` handler.
    -   Example:
        ```typescript
        import { specificFunction } from './src/lib/my-module';
        
        program.command('run').action(async () => {
            await specificFunction();
        });
        ```

## Verification

After creating the files and installing dependencies, verify the CLI works:

```bash
cd <target_directory>
./cli --help
./cli hello
```
