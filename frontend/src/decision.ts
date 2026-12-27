export type DefectType = 'Scratch' | 'Dent' | 'Paint Issue' | 'Missing Component' | 'No Defect';
export type DecisionUpdate = {
  expected_version: number;
  final_defect_type: DefectType;
  comments: string;
};

export function isOverridden(predicted: DefectType, finalDecision: DefectType): boolean {
  return predicted !== finalDecision;
}

export function buildDecisionUpdate(expectedVersion: number, finalDecision: DefectType, comments: string): DecisionUpdate {
  if (!Number.isSafeInteger(expectedVersion) || expectedVersion < 1) {
    throw new RangeError('Inspection version must be a positive integer.');
  }
  if (comments.length > 3000) {
    throw new RangeError('Inspection comments must be 3000 characters or fewer.');
  }
  return { expected_version: expectedVersion, final_defect_type: finalDecision, comments };
}

export function isVersionConflict(status: number): boolean {
  return status === 409;
}

export function findInspectionById<T extends { inspection_id: string }>(
  inspections: readonly T[],
  inspectionId: string,
): T | undefined {
  return inspections.find((inspection) => inspection.inspection_id === inspectionId);
}
