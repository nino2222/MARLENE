package marlene4.cli;

import com.yahoo.labs.samoa.instances.Attribute;
import com.yahoo.labs.samoa.instances.DenseInstance;
import com.yahoo.labs.samoa.instances.Instance;
import com.yahoo.labs.samoa.instances.Instances;
import com.yahoo.labs.samoa.instances.InstancesHeader;
import com.yahoo.labs.samoa.instances.Prediction;
import marlene4.learners.BRMarlene;
import marlene4.learners.BRPWMarlene;
import moa.core.Utils;
import weka.core.converters.ArffLoader.ArffReader;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** One learner, one seed, zero or more training sources, then an ordered target stream. */
public final class RunStream {
    private static final Pattern COUNT = Pattern.compile("(?i)(?:^|\\s)-C\\s+(-?\\d+)(?=\\s|$)");
    private final BRMarlene br;
    private final BRPWMarlene pw;
    private final int labels;
    private final InstancesHeader single, pair;
    private final Map<Integer, int[]> resets = new HashMap<>();

    private static int count(weka.core.Instances schema, int requested) {
        Matcher m = COUNT.matcher(schema.relationName());
        if (m.find()) {
            int declared = Integer.parseInt(m.group(1));
            if (declared <= 0 || (requested != 0 && declared != requested)) {
                throw new IllegalArgumentException("Expected labels first. Check -C and --labels.");
            }
            requested = declared;
        }
        if (requested < 1 || requested >= schema.numAttributes()) {
            throw new IllegalArgumentException("Use --labels L for the first L columns, followed by features.");
        }
        return requested;
    }

    private static InstancesHeader header(List<Attribute> features, boolean paired) {
        List<Attribute> attrs = new ArrayList<>(features);
        if (paired) attrs.add(new Attribute("__condition", List.of("0","1")));
        attrs.add(new Attribute("__response", List.of("0","1")));
        Instances data = new Instances("stream", attrs, 0);
        data.setClassIndex(attrs.size() - 1);
        return new InstancesHeader(data);
    }

    private RunStream(weka.core.Instances schema, String method, int seed, int requested,
                      String drift, String schedule) {
        labels = count(schema, requested);
        List<Attribute> features = new ArrayList<>();
        for (int j = 0; j < schema.numAttributes(); j++) {
            weka.core.Attribute a = schema.attribute(j);
            boolean binary = a.isNominal() && a.numValues() == 2
                    && a.value(0).equals("0") && a.value(1).equals("1");
            if (!binary && a.type() != weka.core.Attribute.NUMERIC) {
                throw new IllegalArgumentException("Use numeric or {0,1} attributes. Check " + a.name());
            }
            if (j >= labels) features.add(binary ? new Attribute(a.name(), List.of("0","1"))
                                                : new Attribute(a.name()));
        }
        single = header(features, false);
        pair = header(features, true);
        if (method.equals("br")) {
            pw = null;
            br = new BRMarlene();
            br.baseLearnerOption.setValueViaCLIString("trees.HoeffdingTree");
            br.numOfLabels.setValue(labels);
            br.randomSeed.setValue(seed);
            br.driftDetectionMethodOption.setValueViaCLIString("DDM");
            if (drift.equals("none")) br.manualSetConceptDriftOption.set();
        } else if (method.equals("brpw")) {
            br = null;
            pw = new BRPWMarlene();
            pw.baseLearnerOption.setValueViaCLIString("trees.HoeffdingTree");
            pw.numOfLabels.setValue(labels);
            pw.randomSeed.setValue(seed);
            pw.driftDetectionMethodOption.setValueViaCLIString("DDM");
            if (drift.equals("none")) pw.manualSetConceptDriftOption.set();
        } else throw new IllegalArgumentException("Unknown method " + method);
        if (!schedule.isEmpty()) {
            if (!drift.equals("none")) throw new IllegalArgumentException("Cannot combine resets and DDM");
            for (String event : schedule.split(";")) {
                String[] parts = event.split(":", -1);
                int row = Integer.parseInt(parts[0]);
                int[] ids = Arrays.stream(parts[1].split(",")).mapToInt(x -> Integer.parseInt(x)-1).toArray();
                if (row < 2 || resets.containsKey(row) || ids.length == 0
                        || Arrays.stream(ids).anyMatch(i -> i < 0 || i >= labels)) {
                    throw new IllegalArgumentException("Check the reset row and label numbers in " + event);
                }
                resets.put(row, ids);
            }
        }
    }

    // Never pass a labelled Weka instance to a learner. The class and condition
    // slots start missing. Only the feature slice is copied from the stream.
    private Instance view(weka.core.Instance row, InstancesHeader header) {
        double[] values = new double[header.numAttributes()];
        Arrays.fill(values, Double.NaN);
        for (int j = labels; j < row.numAttributes(); j++) {
            values[j - labels] = row.value(j);
            if (!Double.isFinite(values[j - labels])) {
                throw new IllegalArgumentException("Missing or infinite feature at column " + (j + 1));
            }
        }
        Instance x = new DenseInstance(1, values);
        x.setDataset(header);
        return x;
    }

    private int feed(ArffReader reader, int domain, BufferedWriter out) throws IOException {
        weka.core.Instances schema = reader.getStructure();
        int n = 0;
        for (weka.core.Instance row; (row = reader.readInstance(schema)) != null;) {
            n++;
            Instance x = view(row, single);
            Instance d = pw == null ? null : view(row, pair);
            Prediction pred = null;
            if (domain == 0) {
                pred = pw == null ? br.getPredictionForInstance(x, null) : pw.getPredictionForInstance(x, d);
            }
            double[] y = new double[labels];
            for (int j = 0; j < labels; j++) {
                y[j] = row.value(j);
                if (y[j] != 0 && y[j] != 1) {
                    throw new IllegalArgumentException("Expected 0 or 1 at row " + n + ", label " + (j+1));
                }
            }
            if (pred != null) {
                StringBuilder line = new StringBuilder().append(n).append(',');
                for (int j = 0; j < labels; j++) line.append(Utils.maxIndex(pred.getVotes(j)));
                line.append(',');
                for (double v : y) line.append((int)v);
                out.write(line.append('\n').toString());
            }
            int[] changed = domain == 0 ? resets.remove(n) : null;
            if (pw == null) {
                br.setNumberOfReset(changed != null, changed);
                br.trainOnInstanceImpl(domain, x, null, y);
            } else {
                pw.setNumberOfReset(changed != null, changed);
                pw.trainOnInstanceImpl(domain, x, d, y);
            }
        }
        if (n == 0) throw new IllegalArgumentException("The stream has no data rows");
        return n;
    }

    // Invoked by marlene.py. A source has a separate domain and never contributes to scores.
    public static void main(String[] args) throws IOException {
        try (var input = Files.newBufferedReader(Path.of(args[0]));
             var output = Files.newBufferedWriter(Path.of(args[1]))) {
            ArffReader target = new ArffReader(input, 0);
            weka.core.Instances schema = target.getStructure();
            RunStream model = new RunStream(schema, args[2], Integer.parseInt(args[3]),
                    Integer.parseInt(args[4]), args[5], args[6]);
            int sourceRows = 0;
            for (int i = 7; i < args.length; i++) {
                try (var file = Files.newBufferedReader(Path.of(args[i]))) {
                    ArffReader source = new ArffReader(file, 0);
                    count(source.getStructure(), model.labels);
                    String mismatch = schema.equalHeadersMsg(source.getStructure());
                    if (mismatch != null) throw new IllegalArgumentException("Source schema mismatch: " + mismatch);
                    sourceRows += model.feed(source, i - 6, null);
                }
            }
            output.write("row,prediction,truth\n");
            int n = model.feed(target, 0, output);
            if (!model.resets.isEmpty()) throw new IllegalArgumentException("Reset after last target row");
            System.out.println(n + "," + model.labels + "," + sourceRows);
        } catch (IllegalArgumentException e) {
            System.err.println(e.getMessage());
            System.exit(2);
        }
    }
}
