package marlene4.learners;

import com.yahoo.labs.samoa.instances.*;
import marlene3.evaluation.SWEvaluation;
import java.nio.file.*;
import java.util.*;

/** Probes exercise the actual BRPW training, aggregation and prediction loops. */
public final class LeakageTest {
    private static void require(boolean valid, String message) {
        if (!valid) throw new AssertionError(message);
    }

    private static Instance row(double... values) {
        List<Attribute> fields = new ArrayList<>();
        fields.add(new Attribute("x"));
        for (int i = 1; i < values.length; i++)
            fields.add(new Attribute("a"+i, List.of("0", "1")));
        Instances schema = new Instances("test", fields, 0);
        schema.setClassIndex(values.length-1);
        Instance row = new DenseInstance(1, values);
        row.setDataset(new InstancesHeader(schema));
        return row;
    }

    private static LPerformance identity() {
        LPerformance p = new LPerformance();
        p.tn = p.tp = p.a = 1;
        return p;
    }

    private static final class FixedBR extends BLearner {
        final int choice;
        boolean predicting = true;
        FixedBR(int choice) {
            this.choice = choice;
            lperfs = new LPerformance[]{new LPerformance(), new LPerformance()};
            lperfs[choice] = identity();
        }
        @Override public void trainOnInstance(Instance x) { predicting = false; }
        @Override public double[] getVotesForInstance(Instance x) {
            if (predicting) require(x.classIsMissing(), "BR saw the response");
            return choice == 0 ? new double[]{1,0} : new double[]{0,1};
        }
    }

    private static final class PairProbe extends DLearner {
        final List<Double> seen = new ArrayList<>();
        double[] training;
        PairProbe() {
            dperfs = new LPerformance[][]{{null,identity()}, {identity(),null}};
        }
        @Override public void trainOnInstance(Instance d) { training = d.toDoubleArray(); }
        @Override public double[] getVotesForInstance(Instance d) {
            if (training == null) require(d.classIsMissing(), "Pair model saw the response");
            seen.add(d.value(1));
            return d.value(1) == 0 ? new double[]{0.75,0.25} : new double[]{0.25,0.75};
        }
    }

    static void checkLearner() {
        BRPWMarlene model = new BRPWMarlene();
        model.numOfLabels.setValue(2);
        model.manualSetConceptDriftOption.set();
        model.baseLearnerOption.setValueViaCLIString("trees.HoeffdingTree");
        model.trainOnInstanceImpl(0, row(1,0), row(1,0,0), new double[]{1,0});
        PairProbe first = new PairProbe(), second = new PairProbe();
        for (int j=0; j<2; j++) model.l_clfs.get(0)[j].set(0, new FixedBR(j));
        model.d_clfs.get(0)[0][1].set(0, first);
        model.d_clfs.get(0)[1][0].set(0, second);
        Prediction reference = null;
        for (int a=0; a<2; a++) for (int b=0; b<2; b++) {
            Instance l = row(3,a), d = row(3,a,b);
            first.seen.clear();
            Prediction prediction = model.getPredictionForInstance(l,d);
            require(first.seen.equals(List.of(0.0,1.0)), "Expected BR predictions in the condition slot");
            require(d.value(1)==a && d.classValue()==b && l.classValue()==a, "Input changed");
            for (int j=0; j<2; j++) {
                double[] votes = prediction.getVotes(j);
                require(votes.length==2 && Arrays.stream(votes).allMatch(Double::isFinite), "Bad vote");
                if (reference != null)
                    require(Arrays.equals(reference.getVotes(j), votes), "Prediction depends on true labels");
            }
            reference = prediction;
        }
        first.seen.clear();
        model.trainOnInstanceImpl(0, row(3,0), row(3,0,1), new double[]{1,0});
        require(Arrays.equals(first.training,new double[]{3,1,0}), "Expected X, Y1, Y2");
        require(Arrays.equals(second.training,new double[]{3,0,1}), "Expected X, Y2, Y1");
        require(first.seen.equals(List.of(1.0,0.0)), "Training update used the wrong condition");
        require(Arrays.equals(first.results2[0][1],new double[]{.25,.75}), "Overwritten vote");
        try {
            model.getPredictionForInstance(row(3,0), row(3,0));
            throw new AssertionError("Accepted missing condition column");
        } catch (IllegalArgumentException expected) {
            // Invalid schemas must never shift a real feature into the condition slot.
        }
    }

    public static void main(String[] args) throws Exception {
        checkLearner();
        // Compare the rolling implementation with the original Java window evaluator.
        SWEvaluation eval = new SWEvaluation(12);
        for (String line : Files.readAllLines(Path.of(args[0])).subList(8,121)) {
            String[] cells = line.split(",");
            double[] y = new double[3];
            Prediction p = new MultiLabelPrediction(3);
            for (int j=0; j<3; j++) {
                int v = cells[1].charAt(j)-'0';
                p.setVotes(j,new double[]{1-v,v});
                y[j] = cells[2].charAt(j)-'0';
            }
            eval.update(p,y);
        }
        System.out.println(eval.getAverageMacroGMean()+","+eval.getAverageMicroGMean()+","+eval.getAverageLSGMean());
    }
}
