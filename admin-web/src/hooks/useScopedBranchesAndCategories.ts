import { useEffect, useMemo, useState } from 'react'
import { apiClient } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import type { BranchItem } from '../types/operations'

export interface ScopedCategoryItem {
  id: number
  name: string
  branch_id?: number | null
  is_active?: boolean
}

export function useScopedBranchesAndCategories() {
  const { user } = useAuth()
  const isSuperAdmin = (user?.role || '').toLowerCase() === 'super_admin'

  const [branches, setBranches] = useState<BranchItem[]>([])
  const [categories, setCategories] = useState<ScopedCategoryItem[]>([])
  const [selectedBranch, setSelectedBranch] = useState<string>('All')
  const [selectedCategory, setSelectedCategory] = useState<string>('All')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [branchRes, catRes] = await Promise.all([
          apiClient.get<BranchItem[]>('/v1/admin/branches?is_active=true'),
          apiClient.get<ScopedCategoryItem[] | { items: ScopedCategoryItem[] }>('/v1/admin/categories'),
        ])
        if (!active) return
        const bList = (Array.isArray(branchRes.data) ? branchRes.data : []).filter((b: any) => b.is_active !== false)
        const rawCats = Array.isArray(catRes.data) ? catRes.data : catRes.data?.items || []
        const cList = rawCats.filter((c) => c.is_active !== false)

        setBranches(bList)
        setCategories(cList)

        if (!isSuperAdmin && bList.length === 1) {
          const defB = String(bList[0].id)
          setSelectedBranch(defB)
          const branchCats = cList.filter((c) => String(c.branch_id ?? '') === defB)
          const hasCatScope =
            Array.isArray(user?.allowed_category_ids) && user.allowed_category_ids.length > 0
          if (hasCatScope && branchCats.length === 1) {
            setSelectedCategory(String(branchCats[0].id))
          }
        }
      } catch {
        // Handled by callers if needed
      }
    }
    load()
    return () => {
      active = false
    }
  }, [isSuperAdmin, user?.allowed_category_ids])

  const filteredCategories = useMemo(() => {
    if (selectedBranch === 'All') return categories
    return categories.filter((c) => String(c.branch_id ?? '') === selectedBranch)
  }, [categories, selectedBranch])

  useEffect(() => {
    if (
      selectedCategory !== 'All' &&
      !filteredCategories.some((c) => String(c.id) === selectedCategory)
    ) {
      setSelectedCategory('All')
    }
  }, [filteredCategories, selectedCategory])

  const isBranchLocked = !isSuperAdmin && branches.length <= 1
  const hasScopedCategories =
    !isSuperAdmin && Array.isArray(user?.allowed_category_ids) && user.allowed_category_ids.length > 0
  const isCategoryLocked = hasScopedCategories && filteredCategories.length <= 1

  return {
    isSuperAdmin,
    branches,
    categories,
    filteredCategories,
    selectedBranch,
    setSelectedBranch,
    selectedCategory,
    setSelectedCategory,
    isBranchLocked,
    isCategoryLocked,
  }
}
