// Match membership_key_family for legacy records and older API responses.
export function isStudentPlan(key, plan) {
  if (plan?.student_format) return true;
  return [key, plan?.label].some(value => {
    const name = String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ')
      .replace(/\b(?:memberships?|members?|plans?)\b/g, ' ').trim().replace(/\s+/g, ' ');
    return /^(?:(?:ug|under ?graduate) )?students?$/.test(name);
  });
}
