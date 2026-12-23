import ExternalLink from '../../ui/ExternalLink'

// The best playlist for the whole skill, shown once. Steps have videos of their own.
export default function CourseVideo({ course }) {
  if (!course) return null
  return (
    <section aria-labelledby="course-video-title" className="mt-4">
      <h2 id="course-video-title" className="text-lg font-bold">
        Whole course on video
      </h2>
      <div className="mt-2 border border-line bg-surface p-3">
        <ExternalLink href={course.url} className="font-bold">
          {course.title}
        </ExternalLink>
        <p className="text-[0.8125rem] text-muted">{course.channel}</p>
      </div>
    </section>
  )
}
