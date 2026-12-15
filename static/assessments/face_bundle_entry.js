import * as tf from "@tensorflow/tfjs-core";
import "@tensorflow/tfjs-backend-webgl";
import * as blazeface from "@tensorflow-models/blazeface";

window.PrepwiseFaceDetector = {
  initialize: async () => {
    await tf.ready();
    await tf.setBackend("webgl");
    await tf.ready();
    return blazeface.load({
      maxFaces: 5,
      scoreThreshold: 0.75,
      iouThreshold: 0.3,
    });
  },
  estimateFaces: (model, video) => model.estimateFaces(video, false),
};
