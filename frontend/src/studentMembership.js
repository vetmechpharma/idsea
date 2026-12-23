// Match membership_key_family for legacy records and older API responses.
export function isStudentPlan(key, plan) {
  if (plan?.student_format) return true;
  return [key, plan?.label].some(value => {
    const name = String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ')
      .replace(/\b(?:memberships?|members?|plans?)\b/g, ' ').trim().replace(/\s+/g, ' ');
    return /^(?:(?:ug|under ?graduate) )?students?$/.test(name);
  });
}

export function isInternationalPlan(key, plan) {
  if (typeof plan?.international_format === 'boolean') return plan.international_format;
  return [key, plan?.label].some(value => {
    const name = String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ')
      .replace(/\b(?:memberships?|members?|plans?)\b/g, ' ').trim().replace(/\s+/g, ' ');
    return /^international(?: delegates?)?$/.test(name);
  });
}

export function membershipFees(plan) {
  const fees = [];
  if (isInternationalPlan(plan.key, plan) && Number(plan.fee_usd) > 0) fees.push('$' + Number(plan.fee_usd).toLocaleString('en-US'));
  if (Number(plan.fee_inr) > 0) fees.push('₹' + Number(plan.fee_inr).toLocaleString('en-IN'));
  return fees.join(' / ') || 'Fee not configured';
}
