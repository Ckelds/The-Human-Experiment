import { CalculateMetadataFunction, Composition } from "remotion";
import "./fonts";
import { HX, type HXProps } from "./hx/HX";

const FPS = 30;
const meta: CalculateMetadataFunction<HXProps> = async ({ props }) => ({
  durationInFrames: Math.max(1, props.durationInFrames),
});

const defaults: HXProps = {
  fps: FPS,
  durationInFrames: 150,
  audio: "",
  title: "Preview",
  scenes: [{ start: 0, end: 5, chapter: 0, silent: true, shots: [{ type: "question", text: "Which line matches?" }] }],
  captions: [],
  chapters: [],
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="HXLong" component={HX} width={1920} height={1080} fps={FPS}
      durationInFrames={150} defaultProps={defaults} calculateMetadata={meta} />
    <Composition id="HXShort" component={HX} width={1080} height={1920} fps={FPS}
      durationInFrames={150} defaultProps={defaults} calculateMetadata={meta} />
  </>
);
