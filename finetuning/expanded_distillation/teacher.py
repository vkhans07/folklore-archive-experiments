"""Reuse the budget-locked teacher against the expanded frozen source bundle."""
from finetuning.distillation import gemini_teacher
from .prepare import OUT

if __name__ == '__main__':
    gemini_teacher.OUT = OUT
    gemini_teacher.main()
