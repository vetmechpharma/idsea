import {isStudentPlan} from './studentMembership';

test('recognises student keys and configured labels without changing other plans', () => {
  for (const key of ['student', 'students_membership', 'ug_students', 'UG Student Membership', 'under_graduate_students']) {
    expect(isStudentPlan(key)).toBe(true);
  }
  expect(isStudentPlan('custom', {label: 'UG Students'})).toBe(true);
  expect(isStudentPlan('custom', {student_format: true})).toBe(true);
  for (const key of ['academic', 'farmer', 'international', 'corporate', 'entrepreneur', 'student_sponsor']) {
    expect(isStudentPlan(key)).toBe(false);
  }
});
