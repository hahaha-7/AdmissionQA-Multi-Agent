"""Optional alternate entry. Existing src.graph.app is left unchanged."""
from .scope_workflow.graph_adapter import create_scoped_app,ScopedState

__all__=['create_scoped_app','ScopedState']
