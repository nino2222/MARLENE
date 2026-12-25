package marlene4.learners;

import com.yahoo.labs.samoa.instances.Instance;
import moa.classifiers.core.driftdetection.ChangeDetector;
import java.lang.reflect.Method;

/** Keep the optional two-argument DDM_OCI interface for existing installations. */
final class DriftInput {
    private DriftInput() {}

    private static final Method OCI = findOCI();
    static final String DEFAULT = OCI == null ? "DDM" : "DDM_OCI";

    private static Method findOCI() {
        try {
            Class<?> type = Class.forName("moa.classifiers.core.driftdetection.DDM_OCI");
            return type.getMethod("input", double.class, Instance.class);
        } catch (ClassNotFoundException absentFromStockMOA) {
            return null;
        } catch (NoSuchMethodException e) {
            throw new IllegalStateException("DDM_OCI must implement input(double, Instance)", e);
        }
    }

    static void update(ChangeDetector detector, double error, Instance example) {
        if (OCI == null || !OCI.getDeclaringClass().isInstance(detector)) {
            detector.input(error);
            return;
        }
        try {
            OCI.invoke(detector, error, example);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("DDM_OCI could not process the example", e);
        }
    }
}
