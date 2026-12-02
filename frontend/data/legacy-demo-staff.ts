/**
 * Display-only names/roles from the supplied legacy HTML. They are not staff
 * accounts and must not be treated as payroll, target, or attribution records.
 */
export const legacyDemoStaff = [
  { name: 'Rohan Joshi', role: 'sales_manager', department: 'Sales' },
  { name: 'Sneha Patil', role: 'finance_manager', department: 'Finance' },
  { name: 'Amit Kulkarni', role: 'led_operations_manager', department: 'DOOH Ops' },
  { name: 'Neha Deshpande', role: 'campaign_manager', department: 'Execution' },
] as const;
