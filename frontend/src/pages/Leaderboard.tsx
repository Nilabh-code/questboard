/** Public scoreboard: ranks and points only, with a crown on the top three. */
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { CategoryOut, LeaderboardRow } from '../api/types'
import { Card, Notice, Pill, Select } from '../components/ui'
import { useTeam } from '../state/TeamContext'

const crowns = ['Gold crown', 'Silver crown', 'Bronze crown'] as const
const accents = ['vermilion', 'ink', 'mint'] as const

export default function Leaderboard() {
  const { team } = useTeam()
  const teamId = team?.team_id ?? ''
  const [rows, setRows] = useState<LeaderboardRow[]>([])
  const [categories, setCategories] = useState<CategoryOut[]>([])
  const [categoryId, setCategoryId] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // No team means there is no category endpoint to call; avoid `/api/teams//categories`.
    if (!teamId) {
      setCategories([])
      return
    }
    let active = true
    void api<CategoryOut[]>(`/api/teams/${encodeURIComponent(teamId)}/categories`)
      .then((items) => { if (active) setCategories(Array.isArray(items) ? items : []) })
      .catch(() => { if (active) setCategories([]) })
    return () => { active = false }
  }, [teamId])

  useEffect(() => {
    let active = true
    const query = new URLSearchParams({ team_id: teamId })
    if (categoryId) query.set('category_id', categoryId)
    void api<LeaderboardRow[]>(`/api/leaderboard?${query.toString()}`)
      .then((items) => {
        if (!active) return
        setRows(Array.isArray(items) ? items : [])
        setError(null)
      })
      .catch((cause) => {
        if (!active) return
        setRows([])
        setError(cause instanceof Error ? cause.message : 'The leaderboard could not be loaded.')
      })
    return () => { active = false }
  }, [teamId, categoryId])

  return (
    <section>
      <p className="font-display text-sm opacity-60">Live standings</p>
      <h1 className="mt-3 font-display text-5xl leading-[0.98] tracking-[-0.05em] md:text-6xl">
        Points on the board.
      </h1>
      <p className="mt-6 max-w-xl text-base leading-relaxed opacity-70">
        Points are awarded once, when a finished gig is approved. Ties keep the order the API returns.
      </p>

      <div className="mt-10 max-w-md">
        <label htmlFor="leaderboard-category" className="block font-display text-sm">Category</label>
        <div className="mt-2">
          <Select
            id="leaderboard-category"
            value={categoryId}
            onChange={(event) => setCategoryId(event.target.value)}
          >
            <option value="">All categories</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>{category.name}</option>
            ))}
          </Select>
        </div>
      </div>

      {error && <div className="mt-8 max-w-2xl"><Notice tone="vermilion">{error}</Notice></div>}

      <div className="mt-12 max-w-3xl">
        {rows.length === 0 && !error && (
          <Notice>No scores yet. Approved work will appear here.</Notice>
        )}
        {rows.map((row, index) => {
          const crown = index < 3 ? crowns[index] : null
          return (
            <Card
              key={row.user_id}
              accent={crown ? accents[index] : 'ink'}
              className="mt-4 p-5"
            >
              <div className="flex flex-wrap items-center gap-4">
                <span className="w-8 font-display text-2xl tabular-nums opacity-50">{row.rank}</span>
                {crown && (
                  <span
                    role="img"
                    aria-label={crown}
                    className="font-display text-2xl text-vermilion"
                  >
                    ♛
                  </span>
                )}
                <span className="flex-1 font-display text-xl tracking-[-0.02em]">{row.name}</span>
                {index === 0 && <Pill tone="vermilion">Leader</Pill>}
                <span className="font-display text-2xl tabular-nums">{row.points}</span>
              </div>
            </Card>
          )
        })}
      </div>
    </section>
  )
}
