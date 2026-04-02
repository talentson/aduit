import { create } from 'zustand'

interface BidReviewState {
  selectedProject: string | null
  reviewResults: any[]
  setSelectedProject: (id: string | null) => void
  setReviewResults: (results: any[]) => void
}

export const useBidReviewStore = create<BidReviewState>((set) => ({
  selectedProject: null,
  reviewResults: [],
  setSelectedProject: (id) => set({ selectedProject: id }),
  setReviewResults: (results) => set({ reviewResults: results }),
}))
