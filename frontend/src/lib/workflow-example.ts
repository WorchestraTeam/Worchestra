export const WORKFLOW_EXAMPLE = `name: "Example workflow"
description: "A simple workflow with dependent jobs"
version: "1.0"

jobs:
  setup:
    name: "Prepare data"
    src: "setup.py"
    outputs:
      data:

  process:
    name: "Process data"
    src: "process.py"
    inputs:
      data:
        needed: true
    outputs:
      result:
`;