// One real card from the CS50P entry in the course catalogue, so a first visitor sees what they will get.
import { CardFace } from '../pathway/StepCard'

const CONDITIONALS = {
  position: 2,
  title: 'Conditionals',
  goal: 'Branch with if, elif and else',
  hours: 8,
  key_points: [],
  resources: [{ kind: 'lecture', title: 'Conditionals', url: 'https://cs50.harvard.edu/python/weeks/1/', source: 'Harvard University' }],
  problem_sets: [{ name: 'Problem Set 1', url: 'https://cs50.harvard.edu/python/psets/1/' }],
  book: null,
}

export default function SampleCard() {
  return (
    <figure aria-labelledby="sample-label" className="mt-10">
      <figcaption id="sample-label" className="mb-2 text-sm text-muted">
        A card from the Python pathway
      </figcaption>
      <CardFace step={CONDITIONALS} />
    </figure>
  )
}
