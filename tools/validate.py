#!/usr/bin/env python3
"""
Garmin Strength Workout JSON Validator

Validates workout JSON files against the expected structure.
"""

import json
import sys
from pathlib import Path
from typing import Any


class ValidationError(Exception):
    """Custom validation error with path context."""
    pass


def validate_sport_type(obj: dict, path: str = "") -> list[str]:
    """Validate sportType object."""
    errors = []
    required = ["sportTypeId", "sportTypeKey"]
    for field in required:
        if field not in obj:
            errors.append(f"{path}: Missing required field '{field}'")
    
    if obj.get("sportTypeId") != 5:
        errors.append(f"{path}: sportTypeId should be 5 for strength_training")
    if obj.get("sportTypeKey") != "strength_training":
        errors.append(f"{path}: sportTypeKey should be 'strength_training'")
    
    return errors


def validate_step_type(obj: dict, path: str, expected_id: int) -> list[str]:
    """Validate stepType object."""
    errors = []
    if "stepTypeId" not in obj:
        errors.append(f"{path}: Missing stepTypeId")
    elif obj["stepTypeId"] != expected_id:
        errors.append(f"{path}: Unexpected stepTypeId {obj['stepTypeId']}, expected {expected_id}")
    return errors


def validate_end_condition(obj: dict, path: str) -> list[str]:
    """Validate endCondition object."""
    errors = []
    if "conditionTypeId" not in obj:
        errors.append(f"{path}: Missing conditionTypeId")
    if "conditionTypeKey" not in obj:
        errors.append(f"{path}: Missing conditionTypeKey")
    
    # Validate common mistakes
    cid = obj.get("conditionTypeId")
    ckey = obj.get("conditionTypeKey")
    
    valid_combos = {
        2: "time",
        7: "iterations",
        10: "reps",
        1: "lap.button"
    }
    
    if cid in valid_combos and ckey != valid_combos[cid]:
        errors.append(f"{path}: conditionTypeId {cid} should have key '{valid_combos[cid]}', got '{ckey}'")
    
    return errors


def validate_executable_step(step: dict, path: str) -> list[str]:
    """Validate an ExecutableStepDTO."""
    errors = []
    
    if "stepOrder" not in step:
        errors.append(f"{path}: Missing stepOrder")
    
    if "stepType" not in step:
        errors.append(f"{path}: Missing stepType")
    else:
        step_type_id = step["stepType"].get("stepTypeId")
        if step_type_id == 3:  # interval (exercise)
            if "category" not in step:
                errors.append(f"{path}: Exercise step missing 'category' field")
            if "exerciseName" not in step:
                errors.append(f"{path}: Exercise step missing 'exerciseName' field")
            
            # Check for common wrong formats
            if "exerciseCategoryDTO" in step:
                errors.append(f"{path}: Using wrong format 'exerciseCategoryDTO' - use 'category' instead")
            if "exerciseNameDTO" in step:
                errors.append(f"{path}: Using wrong format 'exerciseNameDTO' - use 'exerciseName' instead")
        
        elif step_type_id == 5:  # rest
            if "endCondition" in step:
                ec = step["endCondition"]
                if ec.get("conditionTypeId") != 2:
                    errors.append(f"{path}: Rest step should use conditionTypeId 2 (time)")
    
    if "endCondition" in step:
        errors.extend(validate_end_condition(step["endCondition"], f"{path}.endCondition"))
    
    # Validate weight format if present
    if "weightValue" in step:
        if "weightUnit" not in step:
            errors.append(f"{path}: Has weightValue but missing weightUnit")
        else:
            wu = step["weightUnit"]
            if wu.get("unitKey") != "kilogram":
                errors.append(f"{path}: weightUnit.unitKey should be 'kilogram'")
    
    return errors


def validate_repeat_group(group: dict, path: str) -> list[str]:
    """Validate a RepeatGroupDTO."""
    errors = []
    
    if "stepOrder" not in group:
        errors.append(f"{path}: Missing stepOrder")
    
    if "numberOfIterations" not in group:
        errors.append(f"{path}: Missing numberOfIterations")
    
    if "endConditionValue" in group and "numberOfIterations" in group:
        if group["endConditionValue"] != group["numberOfIterations"]:
            errors.append(f"{path}: endConditionValue should match numberOfIterations")
    
    if "endCondition" in group:
        ec = group["endCondition"]
        if ec.get("conditionTypeId") != 7:
            errors.append(f"{path}: RepeatGroup should use conditionTypeId 7 (iterations)")
    
    if "skipLastRestStep" not in group:
        errors.append(f"{path}: Missing skipLastRestStep (should be true)")
    elif group["skipLastRestStep"] != True:
        errors.append(f"{path}: skipLastRestStep should be true to avoid extra rest after last set")
    
    if "workoutSteps" not in group:
        errors.append(f"{path}: Missing workoutSteps")
    else:
        for i, step in enumerate(group["workoutSteps"]):
            step_path = f"{path}.workoutSteps[{i}]"
            if step.get("type") == "ExecutableStepDTO":
                errors.extend(validate_executable_step(step, step_path))
            elif step.get("type") == "RepeatGroupDTO":
                errors.extend(validate_repeat_group(step, step_path))
            else:
                errors.append(f"{step_path}: Unknown step type '{step.get('type')}'")
    
    return errors


def validate_workout(workout: dict) -> list[str]:
    """Validate a complete workout object."""
    errors = []
    
    # Top level validation
    if "sportType" not in workout:
        errors.append("Root: Missing sportType")
    else:
        errors.extend(validate_sport_type(workout["sportType"], "Root.sportType"))
    
    if "workoutName" not in workout:
        errors.append("Root: Missing workoutName")
    
    if "workoutSegments" not in workout:
        errors.append("Root: Missing workoutSegments")
        return errors
    
    for seg_i, segment in enumerate(workout["workoutSegments"]):
        seg_path = f"workoutSegments[{seg_i}]"
        
        if "sportType" in segment:
            errors.extend(validate_sport_type(segment["sportType"], f"{seg_path}.sportType"))
        
        if "workoutSteps" not in segment:
            errors.append(f"{seg_path}: Missing workoutSteps")
            continue
        
        for step_i, step in enumerate(segment["workoutSteps"]):
            step_path = f"{seg_path}.workoutSteps[{step_i}]"
            
            if step.get("type") == "RepeatGroupDTO":
                errors.extend(validate_repeat_group(step, step_path))
            elif step.get("type") == "ExecutableStepDTO":
                errors.extend(validate_executable_step(step, step_path))
            else:
                errors.append(f"{step_path}: Unknown step type '{step.get('type')}'")
    
    return errors


def validate_file(filepath: Path) -> tuple[bool, list[str]]:
    """Validate a workout JSON file."""
    try:
        with open(filepath) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return False, [f"Invalid JSON: {e}"]
    except FileNotFoundError:
        return False, [f"File not found: {filepath}"]
    
    errors = validate_workout(data)
    return len(errors) == 0, errors


def main():
    if len(sys.argv) < 2:
        print("Usage: validate.py <workout.json> [workout2.json ...]")
        print("\nValidates Garmin strength workout JSON files.")
        sys.exit(1)
    
    all_valid = True
    
    for filepath in sys.argv[1:]:
        path = Path(filepath)
        print(f"\n{'='*60}")
        print(f"Validating: {path}")
        print('='*60)
        
        valid, errors = validate_file(path)
        
        if valid:
            print("✅ Valid!")
        else:
            all_valid = False
            print(f"❌ {len(errors)} error(s) found:\n")
            for error in errors:
                print(f"  • {error}")
    
    print(f"\n{'='*60}")
    if all_valid:
        print("All files valid! ✅")
        sys.exit(0)
    else:
        print("Some files have errors ❌")
        sys.exit(1)


if __name__ == "__main__":
    main()
