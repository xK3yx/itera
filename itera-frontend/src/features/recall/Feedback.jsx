// The step's key points on the back of a card, marked once the AI has read the answer.
import { useId } from 'react'

export default function KeyPoints({ points, feedback }) {
  const id = useId()
  return (
    <div className="min-w-0">
      <h3 id={id} className="font-bold leading-[34px]">
        Key points
      </h3>
      {points.length === 0 && <p className="text-muted">This step has no key points.</p>}
      {feedback ? (
        <>
          {feedback.wrong?.map((wrong) => (
            <p key={`${wrong.point}:${wrong.quote}`} className="mb-3 in-[.ruled]:mb-[34px]">
              <strong>Check this:</strong> &quot;{wrong.quote}&quot;. {wrong.correction}
            </p>
          ))}
          <ul aria-label="Feedback on each key point">
            {points.map((point, n) => (
              <li key={point}>
                <strong>{feedback.covered.includes(n) ? 'Covered' : 'Missed'}:</strong> {point}
              </li>
            ))}
          </ul>
          {feedback.advice && <p className="mt-3 in-[.ruled]:mt-[34px]">{feedback.advice}</p>}
          <p className="text-muted">AI feedback, based only on this step's key points.</p>
        </>
      ) : (
        <ul aria-labelledby={id} className="list-disc pl-5">
          {points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
