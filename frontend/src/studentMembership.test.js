import {isStudentPlan, isInternationalPlan, membershipFees} from './studentMembership';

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

test('international forms and fee cards follow the selected plan', () => {
  for (const key of ['International', 'international', 'INTERNATIONAL_DELEGATES', 'international-delegate-membership']) {
    expect(isInternationalPlan(key)).toBe(true);
  }
  expect(isInternationalPlan('custom', {label:'International Delegates'})).toBe(true);
  expect(isInternationalPlan('international_student')).toBe(false);
  expect(membershipFees({key:'International',fee_usd:100,fee_inr:10000})).toBe('$100 / ₹10,000');
  expect(membershipFees({key:'International',fee_usd:0,fee_inr:10000})).toBe('₹10,000');
  expect(membershipFees({key:'academic',fee_usd:50,fee_inr:3100})).toBe('₹3,100');
});
