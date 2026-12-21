from __future__ import annotations

import ast
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

Tier = Literal["LOW", "MEDIUM", "HIGH"]
Dimension = Literal["impact", "complexity", "reliance"]


class RiskAppetite(BaseModel):
    max_residual_for_deployment: Tier


class Methodology(BaseModel):
    version: str = Field(min_length=1)
    weights: dict[Dimension, int] = Field(min_length=3)
    tier_matrix: dict[Literal["high", "medium", "low"], list[str]]
    risk_appetite: RiskAppetite
    anchors: dict[Dimension, dict[int, str]]

    @model_validator(mode="after")
    def validate_contract(self) -> Methodology:
        if set(self.weights) != {"impact", "complexity", "reliance"}:
            raise ValueError("weights must define impact, complexity, and reliance")
        if set(self.anchors) != {"impact", "complexity", "reliance"}:
            raise ValueError("anchors must define impact, complexity, and reliance")
        for dimension_anchors in self.anchors.values():
            if set(dimension_anchors) != {1, 2, 3, 4}:
                raise ValueError("each dimension must have anchors 1 through 4")
        if set(self.tier_matrix) != {"high", "medium", "low"}:
            raise ValueError("tier_matrix must define high, medium, and low")
        for expression in (
            expression for expressions in self.tier_matrix.values() for expression in expressions
        ):
            _validate_expression(expression)
        return self


ALLOWED_NODES = (
    ast.Expression,
    ast.BoolOp,
    ast.BinOp,
    ast.UnaryOp,
    ast.Compare,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.And,
    ast.Or,
    ast.Add,
    ast.Mult,
    ast.Mod,
    ast.Sub,
    ast.Eq,
    ast.NotEq,
    ast.Gt,
    ast.GtE,
    ast.Lt,
    ast.LtE,
    ast.Call,
)


def _validate_expression(expression: str) -> None:
    tree = ast.parse(expression, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise ValueError(f"unsupported tier rule expression: {expression}")
        if isinstance(node, ast.Name) and node.id not in {
            "impact",
            "complexity",
            "reliance",
            "max",
        }:
            raise ValueError(f"unsupported tier rule variable: {node.id}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id != "max":
                raise ValueError("only max() calls are allowed in tier rules")


def load_methodology(path: str | Path | None = None) -> Methodology:
    methodology_path = Path(path) if path is not None else Path.cwd() / "methodology.yaml"
    payload = yaml.safe_load(methodology_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("methodology.yaml must contain a mapping")
    return Methodology.model_validate(payload)


def _evaluate_expression(expression: str, values: Mapping[str, int]) -> bool:
    tree = ast.parse(expression, mode="eval")

    def require_int(value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("tier rule values must be integers")
        return value

    def evaluate(node: ast.AST) -> object:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (bool, int)):
                return node.value
            raise ValueError("tier rules may use only booleans and integers")
        if isinstance(node, ast.Name):
            return values[node.id]
        if isinstance(node, ast.BinOp):
            left = evaluate(node.left)
            right = evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return require_int(left) + require_int(right)
            if isinstance(node.op, ast.Sub):
                return require_int(left) - require_int(right)
            if isinstance(node.op, ast.Mult):
                return require_int(left) * require_int(right)
            if isinstance(node.op, ast.Mod):
                return require_int(left) % require_int(right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not bool(evaluate(node.operand))
        if isinstance(node, ast.BoolOp):
            results = [evaluate(value) for value in node.values]
            if isinstance(node.op, ast.And):
                return all(bool(result) for result in results)
            if isinstance(node.op, ast.Or):
                return any(bool(result) for result in results)
        if isinstance(node, ast.Compare):
            left = evaluate(node.left)
            for operator_node, comparator in zip(node.ops, node.comparators, strict=True):
                right = evaluate(comparator)
                if isinstance(operator_node, ast.Eq):
                    matched = left == right
                elif isinstance(operator_node, ast.NotEq):
                    matched = left != right
                elif isinstance(operator_node, ast.Gt):
                    matched = require_int(left) > require_int(right)
                elif isinstance(operator_node, ast.GtE):
                    matched = require_int(left) >= require_int(right)
                elif isinstance(operator_node, ast.Lt):
                    matched = require_int(left) < require_int(right)
                elif isinstance(operator_node, ast.LtE):
                    matched = require_int(left) <= require_int(right)
                else:
                    raise ValueError("unsupported tier comparison")
                if not matched:
                    return False
                left = right
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id != "max":
                raise ValueError("only max() calls are allowed")
            return max(require_int(evaluate(argument)) for argument in node.args)
        raise ValueError("unsupported tier rule expression")

    return bool(evaluate(tree))


def calculate_inherent_tier(
    impact: int,
    complexity: int,
    reliance: int,
    methodology: Methodology | None = None,
) -> Tier:
    for score in (impact, complexity, reliance):
        if score not in {1, 2, 3, 4}:
            raise ValueError("dimension scores must be between 1 and 4")
    config = methodology or load_methodology()
    values = {"impact": impact, "complexity": complexity, "reliance": reliance}
    for tier_name in ("high", "medium", "low"):
        if any(_evaluate_expression(rule, values) for rule in config.tier_matrix[tier_name]):
            return tier_name.upper()  # type: ignore[return-value]
    raise ValueError("tier matrix has no matching rule")
