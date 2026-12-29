import React from 'react';
import {Composition} from 'remotion';
import {DailyReel, RW, RH, FPS} from './DailyReel';
import sample from './sample_props.json';

export const Root: React.FC = () => (
  <Composition id="DailyReel" component={DailyReel as any} durationInFrames={Math.ceil((sample as any).total * FPS)} fps={FPS} width={RW} height={RH}
    defaultProps={sample as any}
    calculateMetadata={({props}: any) => ({durationInFrames: Math.max(30, Math.ceil(props.total * FPS))})} />
);
