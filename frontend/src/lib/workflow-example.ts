export const WORKFLOW_EXAMPLE = `name: "Example workflow"
jobs:
  - id: setup
    scriptName: setup.py
    outputs:
      - name: data
  - id: process
    scriptName: process.py
    inputs:
      - name: data
        sourceKind: jobOutput
        sourceRef: setup.data
    outputs:
      - name: result
start: setup
finish:
  - process
`;
