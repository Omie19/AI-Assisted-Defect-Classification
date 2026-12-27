import { describe, expect, it } from 'vitest';
import { buildDecisionUpdate, findInspectionById, isOverridden, isVersionConflict, type DefectType } from './decision';

const defects: DefectType[] = ['Scratch', 'Dent', 'Paint Issue', 'Missing Component', 'No Defect'];

describe('human confirmation decision', () => {
  it.each(defects)('accepts an unchanged %s prediction', (defect) => {
    expect(isOverridden(defect, defect)).toBe(false);
  });

  it.each(defects.flatMap((predicted) => defects
    .filter((finalDecision) => finalDecision !== predicted)
    .map((finalDecision) => [predicted, finalDecision] as const)))('marks %s changed to %s as an override', (predicted, finalDecision) => {
    expect(isOverridden(predicted, finalDecision)).toBe(true);
  });
});

describe('versioned decision update payload', () => {
  it('includes the loaded version, final result, and comments', () => {
    expect(buildDecisionUpdate(4, 'Paint Issue', 'Discoloration at the edge')).toEqual({
      expected_version: 4,
      final_defect_type: 'Paint Issue',
      comments: 'Discoloration at the edge',
    });
  });

  it('allows an empty optional comment', () => {
    expect(buildDecisionUpdate(1, 'Dent', '').comments).toBe('');
  });

  it('preserves whitespace in comments instead of silently rewriting the engineer’s note', () => {
    expect(buildDecisionUpdate(1, 'Dent', '  near mounting hole  ').comments).toBe('  near mounting hole  ');
  });

  it('allows the backend maximum comment length', () => {
    expect(buildDecisionUpdate(2, 'Scratch', 'x'.repeat(3000)).comments).toHaveLength(3000);
  });

  it('rejects comments longer than the backend limit', () => {
    expect(() => buildDecisionUpdate(2, 'Scratch', 'x'.repeat(3001))).toThrow(RangeError);
  });

  it.each([0, -1, 1.5, Number.NaN, Number.POSITIVE_INFINITY])('rejects invalid expected version %s', (version) => {
    expect(() => buildDecisionUpdate(version, 'Dent', '')).toThrow(RangeError);
  });
});

describe('optimistic concurrency response handling', () => {
  it('treats HTTP 409 as a stale-version conflict', () => {
    expect(isVersionConflict(409)).toBe(true);
  });

  it.each([200, 400, 401, 403, 404, 422, 500, 503])('does not treat HTTP %s as a version conflict', (status) => {
    expect(isVersionConflict(status)).toBe(false);
  });
});

describe('reload latest inspection', () => {
  const records = [
    { inspection_id: 'INS-00001', version: 1, final_defect_type: 'Dent' },
    { inspection_id: 'INS-00002', version: 3, final_defect_type: 'Paint Issue' },
  ];

  it('finds a record by its stable inspection ID', () => {
    expect(findInspectionById(records, 'INS-00002')).toEqual(records[1]);
  });

  it('returns undefined when the requested inspection is missing', () => {
    expect(findInspectionById(records, 'INS-99999')).toBeUndefined();
  });

  it('uses the latest version from the refreshed response', () => {
    const refreshed = [{ inspection_id: 'INS-00002', version: 4, final_defect_type: 'Scratch' }];
    expect(findInspectionById(refreshed, 'INS-00002')?.version).toBe(4);
  });
});
