"""What the user has entered in the main window, independent of Qt."""

from pydantic import BaseModel

from las_trx.config import TransformConfig


class FormState(BaseModel):
    config: TransformConfig
    input_pattern: str
    output_pattern: str

    def problems(self) -> list[str]:
        """Reasons the form can't be run yet. Empty when it's ready."""
        issues = []
        if not self.input_pattern.strip():
            issues.append("Input file path is required")
        if not self.output_pattern.strip():
            issues.append("Output file path is required")
        if self.config.origin == self.config.destination:
            issues.append("Origin and destination configurations are identical - no transformation needed")
        if self.config.max_workers < 1:
            issues.append("Worker count must be at least 1")
        return issues
