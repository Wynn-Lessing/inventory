import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import dayjs from 'dayjs'
import type { Filters } from '../types'

type FilterContextValue = {
  filters: Filters
  setFilters: (filters: Filters) => void
}

const FilterContext = createContext<FilterContextValue | null>(null)

export function FilterProvider({ children }: { children: ReactNode }) {
  const [filters, setFilters] = useState<Filters>(() => ({
    start_date: dayjs().subtract(29, 'day').format('YYYY-MM-DD'),
    end_date: dayjs().format('YYYY-MM-DD'),
  }))
  const value = useMemo(() => ({ filters, setFilters }), [filters])
  return <FilterContext.Provider value={value}>{children}</FilterContext.Provider>
}

export function useFilters() {
  const context = useContext(FilterContext)
  if (!context) throw new Error('useFilters must be used inside FilterProvider')
  return context
}

