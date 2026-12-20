from src.workflow.workflow_from_yaml import WorkflowFromYaml
from src.workflow.workflow import workflow_repr
from src.workflow.dag_builder import DAGBuilder

loader = WorkflowFromYaml("examples/basic_workflow.yaml")

loader.load()

print("Workflow:")
print(workflow_repr(loader.get()))

builder = DAGBuilder(loader.get())

print("\nDAG:")
builder.build()

print(builder.get())
