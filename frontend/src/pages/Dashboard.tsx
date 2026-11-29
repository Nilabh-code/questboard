import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Card, Pill } from '../components/ui'
import { ROUTES } from '../lib/tokens'
import { useTeam } from '../state/TeamContext'

const managerOptions = [
  {
    title: 'Create a team',
    note: 'Starting fresh',
    href: ROUTES.createTeam,
    accent: 'vermilion',
    body: 'Name your team, choose its colour and get a code to share with the people you invite.',
  },
  {
    title: 'Join with code',
    note: 'Already invited',
    href: ROUTES.joinTeam,
    accent: 'mint',
    body: 'Enter the code a teammate gave you. An owner approves you before the board opens.',
  },
  {
    title: 'Team admin',
    note: 'Keep the board honest',
    href: ROUTES.admin,
    accent: 'ink',
    body: 'Approve members, define what each role can do and manage the categories on the board.',
  },
] as const

const volunteerOptions = [
  {
    title: 'Your tasks',
    note: 'Claimed work',
    href: `${ROUTES.gigs}?view=mine`,
    accent: 'vermilion',
    body: 'The gigs you and your group have claimed, with every version in one place.',
  },
  {
    title: 'Due this week',
    note: 'Deadlines ahead',
    href: `${ROUTES.gigs}?view=mine`,
    accent: 'mint',
    body: 'Check what needs a version before the deadline, then open the gig to add one.',
  },
  {
    title: 'Open the volunteer guide',
    note: 'How the board works',
    href: ROUTES.guide,
    accent: 'ink',
    body: 'Joining, claiming work, reviews and what your role can do — in plain language.',
  },
] as const

const reviewOption = {
  title: 'Needs your reply',
  note: 'Submitted for review',
  href: `${ROUTES.gigs}?view=needs-reply`,
  accent: 'vermilion',
  body: 'Work waiting on your decision. Open the gig to approve it or request changes.',
} as const

export default function Dashboard() {
  const { team, canManageMembers, canManage, canReview } = useTeam()
  // A user without a team still needs the create/join entry points.
  const isManager = !team || (canManageMembers ?? canManage ?? false)
  const options = isManager
    ? managerOptions
    : canReview
      ? [volunteerOptions[0], reviewOption, volunteerOptions[1], volunteerOptions[2]]
      : volunteerOptions

  return (
    <main className="min-h-screen bg-paper text-ink">
      <div className="mx-auto max-w-6xl px-6 py-8 md:px-12 md:py-12">
        <header className="flex items-center justify-between gap-4 border-b border-ink pb-6">
          <span className="font-display text-xl font-semibold tracking-[-0.04em]">Questboard</span>
          <Pill>Dashboard</Pill>
        </header>

        <section className="py-14 md:py-20">
          <h1 className="font-display text-6xl leading-[0.94] tracking-[-0.055em] md:text-8xl">
            {isManager ? 'Two ways in.' : 'Your work, in focus.'}
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed opacity-70">
            {isManager
              ? 'Start something new, or step into a team that is already waiting.'
              : 'Pick up where you left off, check what is due and find the guide when you need it.'}
          </p>

          <div className="mt-14 grid gap-6 md:grid-cols-2">
            {options.map((option) => (
              <Link key={option.title} to={option.href} className="group block focus-visible:outline-offset-4">
                <Card accent={option.accent} className="h-full p-7 md:p-9">
                  <div className="flex items-start justify-between gap-6">
                    <span className="text-sm opacity-60">{option.note}</span>
                    <ArrowUpRight
                      aria-hidden="true"
                      className="h-5 w-5 shrink-0 opacity-60 transition-transform duration-200 group-hover:translate-x-1 group-hover:-translate-y-1"
                    />
                  </div>
                  <h2 className="mt-10 font-display text-4xl tracking-[-0.04em] underline-offset-8 group-hover:underline">
                    {option.title}
                  </h2>
                  <p className="mt-4 max-w-sm text-base leading-relaxed opacity-70">{option.body}</p>
                </Card>
              </Link>
            ))}
          </div>
        </section>

        <footer className="flex justify-between border-t border-ink pt-5 text-xs opacity-60">
          <span>One board. Every kind of work.</span>
          <span>Questboard</span>
        </footer>
      </div>
    </main>
  )
}
