// ── 4 Steady Chauffeurs (Designation: "Driver" for everyone) ────────────────
export interface DriverPayrollProfile {
  empCode: string
  name: string
  designation: 'Driver'
  branch: string
  category: string
  state: 'Maharashtra' | 'Gujarat' | 'Karnataka'
  gender: 'Male' | 'Female'
  doj: string
  pan: string
  pfNo: string
  esicNo: string
  uan: string
  bankName: string
  bankAccount: string
  basic: number
  hra: number
  convenience: number
  otherAllowance: number
  totalPackage: number
}

export const PAYROLL_BRANCHES = ['All Branches', 'Ahmedabad', 'Mumbai', 'Delhi', 'Bangalore', 'Pune']
export const PAYROLL_CATEGORIES = [
  'All Categories',
  'STR - Novotel',
  'STR - Shell',
  'STR - SCB',
  'STR - NIIF',
]

export const STEADY_DRIVERS: DriverPayrollProfile[] = []

// ── Professional Tax Calculator Function (Statutory Rules) ───────────────────
export function calculatePT(grossPay: number, state: string, gender: string = 'Male'): number {
  if (state === 'Maharashtra') {
    if (gender === 'Female' && grossPay < 25000) return 0
    if (grossPay < 7500) return 0
    if (grossPay <= 10000) return 175
    return 200 // Standard (February is 300)
  }
  if (state === 'Gujarat') {
    if (grossPay <= 5999) return 0
    if (grossPay <= 8999) return 80
    if (grossPay <= 11999) return 150
    return 200
  }
  if (state === 'Karnataka') {
    if (grossPay < 15000) return 0
    return 200
  }
  return 200
}
