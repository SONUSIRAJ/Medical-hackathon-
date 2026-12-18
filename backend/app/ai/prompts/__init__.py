"""
ADITYA Personality & Modular Instruction Engine (Phase 2).

Organizes ADITYA's behavior into 14 maintainable categories, validates admin-only
personality settings, protects safety/privacy/emergency rules, and separates
trusted system instructions from untrusted user/document data.
"""

from app.ai.prompts.assembler import AssembledPrompt, InstructionAssembler, instruction_assembler
from app.ai.prompts.config_store import PersonalityConfig, PersonalityConfigStore, personality_store
from app.ai.prompts.modules import INSTRUCTION_MODULES, InstructionModule, get_instruction_modules

__all__ = [
    "AssembledPrompt",
    "INSTRUCTION_MODULES",
    "InstructionAssembler",
    "InstructionModule",
    "PersonalityConfig",
    "PersonalityConfigStore",
    "get_instruction_modules",
    "instruction_assembler",
    "personality_store",
]
