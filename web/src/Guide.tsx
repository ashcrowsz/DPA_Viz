import type {ReactNode} from 'react';
import {VStack} from '@astryxdesign/core/VStack';
import {HStack} from '@astryxdesign/core/HStack';
import {StackItem} from '@astryxdesign/core/Stack';
import {Card} from '@astryxdesign/core/Card';
import {Heading} from '@astryxdesign/core/Heading';
import {Text} from '@astryxdesign/core/Text';
import {Link} from '@astryxdesign/core/Link';
import {Divider} from '@astryxdesign/core/Divider';
import type {Site} from './data';

const P = ({children}: {children: ReactNode}) => <Text as="p" type="large" color="secondary" textWrap="pretty">{children}</Text>;
const Item = ({children}: {children: ReactNode}) => (
  <HStack gap={3} vAlign="start"><Text color="secondary">•</Text><Text type="large" color="secondary" textWrap="pretty">{children}</Text></HStack>
);
const Term = ({t, children}: {t: string; children: ReactNode}) => (
  <VStack gap={1}><Text weight="semibold" type="large">{t}</Text><Text color="secondary" type="large" textWrap="pretty">{children}</Text></VStack>
);
const Section = ({title, children}: {title: string; children: ReactNode}) => (
  <VStack gap={3}><Heading level={2}>{title}</Heading>{children}</VStack>
);

export function Guide({counts}: {counts: Site['counts']}) {
  return (
    <VStack isScrollable height="100%" hAlign="center">
      <VStack maxWidth={760} width="100%" gap={8} paddingInline={6} paddingBlockStart={8} paddingBlockEnd={10}>
        <VStack gap={3}>
          <Heading level={1} type="display-2">How people walk: healthy adults and stroke survivors</Heading>
          <P>This site shows lab recordings of <b>{counts.healthy} healthy adults</b> (aged 21–86) and <b>{counts.stroke} people recovering from a stroke</b>,
            recorded within five months of it. Each person walked barefoot at their own comfortable speed over a 12 m walkway, {counts.strides.toLocaleString()} strides in all.
            The recordings come from the open dataset of Van Criekinge et al. (2023), made at the University of Antwerp's movement lab.</P>
        </VStack>

        <Section title="What was measured">
          <Item><b>Movement:</b> 8 cameras tracked about 40 reflective markers on the skin at 100 frames per second. A standard body model (Vicon Plug-in Gait) turns them into joint angles.</Item>
          <Item><b>Forces:</b> four plates in the floor measured how hard, and in which direction, each foot pushed. Joint moments and powers come from these, but only for steps where one foot landed cleanly on a plate ({counts.clean.toLocaleString()} strides).</Item>
          <Item><b>Muscle activity:</b> sensors on the skin (surface EMG) recorded 14 muscles of the back and legs.</Item>
        </Section>

        <Section title="The gait cycle">
          <P>Every curve and percentage here is placed on the <b>gait cycle</b>, or stride: from one foot touching the ground to the same foot touching it again (0% to 100%).
            In healthy walking that foot is on the ground (<b>stance</b>) for about 60% of the stride, and in the air (<b>swing</b>) for about 40%.</P>
          <HStack gap={1}>
            <StackItem style={{flex: '60 1 0'}}><Card variant="blue" padding={3}><Text size="sm" weight="medium" justify="center" display="block">Stance ≈ 60%: weight acceptance → support → push-off</Text></Card></StackItem>
            <StackItem style={{flex: '40 1 0'}}><Card variant="gray" padding={3}><Text size="sm" weight="medium" justify="center" display="block">Swing ≈ 40%: foot clears the floor</Text></Card></StackItem>
          </HStack>
          <Text type="supporting">After a stroke the stance phase often gets longer, especially on the stronger leg, and the swing of the weaker leg changes.</Text>
        </Section>

        <Section title="Using Compare">
          <Item>Pick a group, person and walking trial for each panel. The arrows step through people, and Options can list them by number, walking speed or number of findings.</Item>
          <Item><b>Body</b> draws a filled figure, <b>Skeleton</b> draws marker lines, and <b>Both</b> overlays them. The left side is blue, the right side red, and the yellow dot is the body's centre of mass, with its path. Drag to rotate both views, scroll to zoom, and press space to play.</Item>
          <Item>The body is built from each person's own markers: joint centres are estimated from the skin markers, and rounded limbs are drawn around them. Limb thickness is the same for everyone, so it shows how someone moves, not their exact shape.</Item>
          <Item><b>Align by stride</b> plays one stride of each person in the same screen time, so a very slow walker and a fast one line up moment by moment.</Item>
          <Item>Under each figure: a plain-language <b>Reading</b>, <b>Metrics</b> against the healthy group, and <b>Curves</b>, whose dashed cursor follows the 3D figure.</Item>
        </Section>

        <Section title="The measures">
          <Term t="Walking speed">Distance covered per second, the single most informative gait number. After stroke, under 0.4 m/s is usually linked to walking mainly at home, 0.4–0.8 m/s to limited walking outdoors, and over 0.8 m/s to independent walking in the community.</Term>
          <Term t="Cadence and stride length">Steps per minute, and the distance of one stride. Speed = stride length × strides per second, so a slower walker may take shorter steps, fewer steps, or both.</Term>
          <Term t="Stance phase and asymmetry">How long each foot stays on the ground. A difference of 5 points or more between legs usually means the person trusts one leg less, and spends less time on it.</Term>
          <Term t="Stride time variability">How much stride duration changes from step to step (coefficient of variation). Healthy walking is very regular, at about 2–3%. Higher values point to less automatic, less stable walking.</Term>
          <Term t="Peak knee flexion in swing">How much the knee bends while the foot swings forward, normally about 55–65°. Too little ("stiff-knee gait") makes it hard to clear the floor, so people hitch the hip up or swing the leg out to the side.</Term>
          <Term t="Hip, knee and ankle range; peak hip extension">How far each joint moves through the stride. Hip extension at the end of stance (the leg trailing behind) is needed for a long step.</Term>
          <Term t="Pelvic obliquity range">How much the pelvis tilts side to side. A large value can mean hip hiking to lift a stiff leg.</Term>
          <Term t="Centre-of-mass vertical excursion">How far the body's centre rises and falls during a stride, normally a few centimetres.</Term>
          <Term t="Peak ankle push-off power">The power the calf muscles produce as the foot pushes off, the main source of forward propulsion. It's often much weaker on the affected side after stroke, and needs a clean force-plate strike.</Term>
          <Term t="Peak vertical ground force">The peak downward push of the foot, as % of body weight. Healthy walking shows two peaks a little above 100%, and slow walking flattens them.</Term>
          <Term t="Muscle activity curves">Tibialis anterior (front of the shin) lifts the foot, active at heel strike and in swing. Gastrocnemius (calf) pushes off, active in late stance. Each person's curves are scaled to their own maximum, so compare timing and shape between people, not height.</Term>
        </Section>

        <Section title="How the readings are made">
          <P>Each value is compared with the {counts.healthy} healthy adults. A finding is marked red when it's more than 2 standard deviations from the healthy mean (or, for speed, under 0.8 m/s), and yellow for differences worth noting. The text names typical explanations from gait research. They are possibilities, not diagnoses.</P>
        </Section>

        <Section title="Limits to keep in mind">
          <Item>Everyone walked at their own speed, and speed itself changes almost every measure. The fairest comparison is a slow healthy walker and a stroke survivor at the same speed: use Population to find them.</Item>
          <Item>The healthy reference covers ages 21–86 together. Ages, sex and which side the stroke affected are in the paper's supplementary tables, not in the files used here.</Item>
          <Item>Force-based measures exist only for steps with a clean force-plate strike: about 2.5 per leg for healthy adults and 1 for stroke survivors. 17 stroke survivors have none.</Item>
          <Item>Three stroke survivors held a physiotherapist's hand while walking, and their panels say so.</Item>
          <Item>This is a research dataset, shown for education and exploration. Nothing here is a medical assessment.</Item>
        </Section>

        <Section title="Methods in brief">
          <P>The raw C3D files were read directly. Gaps of up to 20 frames were filled, then joint angles, forces and markers were low-pass filtered at 10 Hz with zero lag.
            Muscle signals were band-passed at 10–300 Hz, rectified and smoothed over 50 ms. Strides were cut at the recorded foot-strike events and resampled to 101 points.
            Force data was kept only when the stance foot alone stood on the plates it loaded.</P>
        </Section>

        <Divider />
        <Text type="supporting">
          Van Criekinge T, Saeys W, Truijen S, Vereeck L, Sloot LH, Hallemans A. A full-body motion capture gait dataset of 138 able-bodied adults across the
          life span and 50 stroke survivors. <i>Scientific Data</i> 10, 852 (2023). <Link href="https://doi.org/10.1038/s41597-023-02767-y" target="_blank" rel="noopener">doi:10.1038/s41597-023-02767-y</Link> ·
          Data: <Link href="https://doi.org/10.6084/m9.figshare.c.6503791.v1" target="_blank" rel="noopener">Figshare collection</Link>. Built with the Astryx design system.
        </Text>
      </VStack>
    </VStack>
  );
}
